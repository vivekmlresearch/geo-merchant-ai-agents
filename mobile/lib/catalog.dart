/// The geo catalog: A2UI basic Column, Row, Text and Button plus four geo widgets.
library;

import 'dart:math' as math;

import 'package:a2ui_core/a2ui_core.dart';
import 'package:a2ui_flutter/a2ui_flutter.dart';
import 'package:a2ui_flutter/basic_catalog.dart';
import 'package:json_schema_builder/json_schema_builder.dart';
import 'package:material_ui/material_ui.dart';

const catalogId = 'https://github.com/vivekmlresearch/geo-agents-adk/catalogs/geo/v1/catalog.json';

Color _color(Object? hex) {
  final match = RegExp(r'^#([0-9a-fA-F]{6})$').firstMatch('${hex ?? ''}');
  return match == null ? const Color(0xFF4C8DF6) : Color(0xFF000000 | int.parse(match[1]!, radix: 16));
}

CatalogImplementation geoCatalog() => CatalogImplementation(
      id: catalogId,
      components: [
        BasicComponents.column,
        BasicComponents.row,
        BasicComponents.text,
        BasicComponents.button,
        _statTile,
        _barList,
        _geoMap,
        _traceList,
      ],
      functions: const [],
    );

final _statTile = ComponentImplementation(
  name: 'StatTile',
  schema: Schema.object(properties: {'label': Schema.string(), 'value': CommonSchemas.dynamicValue}),
  builder: (context, node, props, buildChild) => Card(
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        Text('${props.value('value') ?? '-'}', style: Theme.of(context).textTheme.headlineSmall),
        Text(props.string('label') ?? ''),
      ]),
    ),
  ),
);

final _barList = ComponentImplementation(
  name: 'BarList',
  schema: Schema.object(properties: {'title': Schema.string(), 'items': CommonSchemas.dynamicValue}),
  builder: (context, node, props, buildChild) {
    final items = props.list('items').whereType<Map>().toList();
    final peak = items.fold<double>(1e-9, (m, i) => math.max(m, (i['value'] as num).toDouble()));
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(props.string('title') ?? '', style: Theme.of(context).textTheme.titleSmall),
      for (final item in items)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${item['label']}: ${item['value']}'),
            LinearProgressIndicator(value: (item['value'] as num) / peak, color: _color(item['color'])),
          ]),
        ),
    ]);
  },
);

final _geoMap = ComponentImplementation(
  name: 'GeoMap',
  schema: Schema.object(properties: {'layers': CommonSchemas.dynamicValue}),
  builder: (context, node, props, buildChild) {
    final layers = props.value('layers');
    final features = layers is Map ? [for (final list in layers.values) ...(list as List).whereType<Map>()] : <Map>[];
    return AspectRatio(
      aspectRatio: 5 / 3,
      child: CustomPaint(painter: MapPainter(features), child: const SizedBox.expand()),
    );
  },
);

final _traceList = ComponentImplementation(
  name: 'TraceList',
  schema: Schema.object(properties: {'steps': CommonSchemas.dynamicValue}),
  builder: (context, node, props, buildChild) => ExpansionTile(
    title: const Text('How was this answer made?'),
    children: [
      for (final step in props.list('steps').whereType<Map>())
        ListTile(title: Text('${step['title']}'), subtitle: Text('${step['why']}\n${step['tech']}')),
    ],
  ),
);

/// Schematic map of GeoJSON features (points, lines and polygons).
class MapPainter extends CustomPainter {
  MapPainter(this.features);
  final List<Map> features;

  static List<List> _points(Map geometry) {
    final c = geometry['coordinates'] as List;
    return switch (geometry['type']) {
      'Point' => [c],
      'LineString' => c.cast<List>(),
      'MultiPolygon' => [for (final polygon in c) for (final ring in polygon as List) ...(ring as List).cast<List>()],
      _ => [for (final ring in c) ...(ring as List).cast<List>()],
    };
  }

  @override
  void paint(Canvas canvas, Size size) {
    final all = [for (final f in features) ..._points(f['geometry'] as Map)];
    if (all.isEmpty) return;
    final lats = [for (final p in all) (p[1] as num).toDouble()];
    final k = math.cos((lats.reduce(math.min) + lats.reduce(math.max)) / 2 * math.pi / 180);
    final xs = [for (final p in all) (p[0] as num) * k];
    final minX = xs.reduce(math.min).toDouble(), maxX = xs.reduce(math.max).toDouble();
    final minY = lats.reduce(math.min), maxY = lats.reduce(math.max);
    const pad = 16.0;
    final scale = math.min((size.width - 2 * pad) / math.max(maxX - minX, 1e-6),
        (size.height - 2 * pad) / math.max(maxY - minY, 1e-6));
    final dx = (size.width - (maxX - minX) * scale) / 2, dy = (size.height - (maxY - minY) * scale) / 2;
    Offset at(List p) => Offset(dx + ((p[0] as num) * k - minX) * scale, dy + (maxY - (p[1] as num)) * scale);

    for (final f in features) {
      final geometry = f['geometry'] as Map;
      final props = f['properties'] as Map;
      final color = _color(props['color']);
      final points = [for (final p in _points(geometry)) at(p)];
      if (geometry['type'] == 'Point') {
        canvas.drawCircle(points.first, 5, Paint()..color = color);
        continue;
      }
      final line = geometry['type'] == 'LineString';
      canvas.drawPath(
        Path()..addPolygon(points, !line),
        Paint()
          ..color = line ? color : color.withValues(alpha: 0.15 + 0.7 * ((props['intensity'] as num?) ?? 0))
          ..style = line ? PaintingStyle.stroke : PaintingStyle.fill
          ..strokeWidth = 5,
      );
    }
  }

  @override
  bool shouldRepaint(MapPainter old) => old.features != features;
}
