import 'package:genui/genui.dart';

/// Optional adapter for GenUI's own A2UI version. Keep untrusted widgets
/// outside the production renderer until their catalog has been checked.
Stream<GenerationEvent> merchantEvents(Stream<Map<String, dynamic>> events) {
  final text = events
      .where((event) => event['type'] == 'TEXT_MESSAGE_CONTENT')
      .map((event) => event['delta'] as String);
  return text.transform(const A2uiParserTransformer());
}
