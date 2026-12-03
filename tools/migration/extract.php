<?php
/**
 * One-off: read the old Drupal 7 ELIXIR-GR database and write all published
 * content as JSON, with text bodies already passed through Drupal's own
 * text filters (line breaks -> paragraphs, URLs -> links, allowed tags).
 *
 * Usage: php extract.php <drupal_root> <db_name> <out.json>
 *   <drupal_root>  extracted "www" folder of the old site (for filter code)
 *   <db_name>      local MySQL/MariaDB database with the imported dump
 *                  (connects as the current OS user via the local socket)
 */
error_reporting(E_ALL & ~E_DEPRECATED & ~E_NOTICE & ~E_WARNING);
[$_, $root, $dbname, $out] = $argv + [null, null, null, null];
if (!$out) { fwrite(STDERR, "usage: php extract.php <drupal_root> <db_name> <out.json>\n"); exit(1); }

define('DRUPAL_ROOT', $root);
require DRUPAL_ROOT . '/includes/bootstrap.inc';
require DRUPAL_ROOT . '/includes/unicode.inc';
require DRUPAL_ROOT . '/includes/common.inc';
require DRUPAL_ROOT . '/modules/filter/filter.module';

$db = new mysqli('localhost', get_current_user(), '', $dbname);
$db->set_charset('utf8');

function rows($sql) { global $db; $r = $db->query($sql); if (!$r) die($db->error . "\n$sql\n"); return $r->fetch_all(MYSQLI_ASSOC); }

/** Apply the Drupal text format the way the old site rendered it. */
function render_text($text, $format) {
  if ($text === null || $text === '') return '';
  $url = (object) ['settings' => ['filter_url_length' => 72]];
  switch ($format) {
    case 'filtered_html':
      $text = _filter_url($text, $url);
      $text = filter_xss($text, ['a', 'em', 'strong', 'cite', 'blockquote', 'code', 'ul', 'ol', 'li', 'dl', 'dt', 'dd']);
      $text = _filter_autop($text);
      return _filter_htmlcorrector($text);
    case 'plain_text':
      $text = check_plain($text);
      $text = _filter_url($text, $url);
      return _filter_autop($text);
    case 'full_html':
    default:
      $text = _filter_url($text, $url);
      $text = _filter_autop($text);
      return _filter_htmlcorrector($text);
  }
}

/** Multi-value field values for a node, ordered by delta. */
function field_values($field, $nid, $cols) {
  $sel = implode(', ', array_map(fn($c) => "{$field}_{$c} AS `$c`", $cols));
  return rows("SELECT $sel FROM field_data_$field WHERE entity_type='node' AND entity_id=$nid AND deleted=0 ORDER BY delta");
}

$nodes = [];
foreach (rows("SELECT nid, tnid, type, language, title, created, changed, promote, sticky FROM node WHERE status=1 AND type<>'article' ORDER BY nid") as $n) {
  $nid = (int) $n['nid'];
  $node = [
    'nid' => $nid, 'tnid' => (int) $n['tnid'], 'type' => $n['type'], 'language' => $n['language'],
    'title' => trim($n['title']), 'created' => (int) $n['created'], 'changed' => (int) $n['changed'],
    'sticky' => (int) $n['sticky'],
  ];
  foreach (field_values('body', $nid, ['value', 'summary', 'format']) as $b) {
    $node['body'] = render_text($b['value'], $b['format']);
    $node['body_format'] = $b['format'];
    $node['summary'] = $b['summary'] ? render_text($b['summary'], $b['format']) : '';
  }
  switch ($n['type']) {
    case 'news':
      $d = field_values('field_publish_date', $nid, ['value']);
      $node['publish_date'] = $d ? $d[0]['value'] : null;
      break;
    case 'page':
      $node['images'] = array_column(rows("SELECT f.uri FROM field_data_field_page_image i JOIN file_managed f ON f.fid=i.field_page_image_fid WHERE i.entity_id=$nid"), 'uri');
      break;
    case 'services':
      $d = field_values('field_description', $nid, ['value', 'format']);
      $node['description'] = $d ? render_text($d[0]['value'], $d[0]['format']) : '';
      $node['url'] = array_column(field_values('field_url', $nid, ['url']), 'url');
      $node['service_type'] = array_column(field_values('field_service_type', $nid, ['value']), 'value');
      $node['institutions'] = array_column(field_values('field_institution_2', $nid, ['value']), 'value');
      $node['tags'] = array_column(field_values('field_service_tags', $nid, ['value']), 'value');
      break;
    case 'partner':
      $node['logo'] = array_column(rows("SELECT f.uri FROM field_data_field_logo l JOIN file_managed f ON f.fid=l.field_logo_fid WHERE l.entity_id=$nid"), 'uri');
      $node['link'] = array_column(field_values('field_link', $nid, ['url']), 'url');
      $node['order'] = array_column(field_values('field_order', $nid, ['value']), 'value');
      $s = field_values('field_services_currently_offered', $nid, ['value', 'format']);
      $node['services_offered'] = $s ? render_text($s[0]['value'], $s[0]['format']) : '';
      $node['representatives'] = field_values('field_scientific_representative', $nid, ['url', 'title']);
      $node['institution_type'] = array_column(field_values('field_institutiontype', $nid, ['value']), 'value');
      break;
    case 'training_services':
      $node['institutions'] = array_column(field_values('field_institution_3', $nid, ['value']), 'value');
      $node['categories'] = array_column(field_values('field_category', $nid, ['value']), 'value');
      $node['training_type'] = array_column(field_values('field_type', $nid, ['value']), 'value');
      $node['audience'] = array_column(field_values('field_target_audience', $nid, ['value']), 'value');
      $node['dates'] = field_values('field_date', $nid, ['value', 'value2']);
      $node['location'] = array_column(field_values('field_location', $nid, ['value']), 'value');
      break;
    case 'events':
      $node['dates'] = field_values('field_date', $nid, ['value', 'value2']);
      $node['event_type'] = array_column(field_values('field_event_type', $nid, ['value']), 'value');
      $d = field_values('field_event_description', $nid, ['value', 'format']);
      $node['event_description'] = $d ? render_text($d[0]['value'], $d[0]['format']) : '';
      $node['location'] = array_column(field_values('field_location', $nid, ['value']), 'value');
      break;
  }
  $nodes[] = $node;
}

$menus = rows("SELECT mlid, plid, menu_name, link_path, link_title, language, weight, hidden, options FROM menu_links
  WHERE menu_name IN ('main-menu','menu-navigation-about','menu-navigation-services','menu-navigation-services-individ','menu-partners-navigation-about','menu-pilot-actions')
  ORDER BY menu_name, plid, weight, mlid");
foreach ($menus as &$m) {
  $o = @unserialize($m['options']);
  $m['fragment'] = is_array($o) && !empty($o['fragment']) ? $o['fragment'] : null;
  unset($m['options']);
}
unset($m);

// Intro texts ("header" areas) of the service listing pages, with Greek translations.
$view_headers = [];
foreach (rows("SELECT v.name, d.display_options FROM views_view v JOIN views_display d ON d.vid=v.vid
  WHERE d.id='default' AND v.name IN ('service_page','computational','data','tools','interoperability_standards')") as $v) {
  $o = @unserialize($v['display_options']);
  $en = '';
  foreach (($o['header'] ?? []) as $h) if (!empty($h['content'])) $en .= $h['content'];
  $name = $db->real_escape_string($v['name']);
  $el = rows("SELECT t.translation FROM locales_source s JOIN locales_target t ON t.lid=s.lid
    WHERE t.language='el' AND s.textgroup='views' AND s.context='$name:default:header:views:area:content'");
  $view_headers[$v['name']] = [
    'en' => render_text($en, 'full_html'),
    'el' => $el ? render_text($el[0]['translation'], 'full_html') : '',
  ];
}

file_put_contents($out, json_encode([
  'nodes' => $nodes,
  'view_headers' => $view_headers,
  'menus' => $menus,
  'aliases' => rows("SELECT source, alias, language FROM url_alias"),
], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES));
fwrite(STDERR, count($nodes) . " nodes, " . count($menus) . " menu links -> $out\n");
