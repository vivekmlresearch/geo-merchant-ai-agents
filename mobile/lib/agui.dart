/// Minimal AG-UI client: POST a RunAgentInput, read server-sent events.
library;

import 'dart:convert';

import 'package:http/http.dart' as http;

const serverUrl = String.fromEnvironment('GEO_URL', defaultValue: 'http://10.0.2.2:8080');

Map<String, dynamic>? parseSseLine(String line) => line.startsWith('data:')
    ? jsonDecode(line.substring(5).trimLeft()) as Map<String, dynamic>
    : null;

Stream<Map<String, dynamic>> runAgent(String question,
    {required String threadId, String? sessionId, http.Client? client}) async* {
  final own = client ?? http.Client();
  final runId = 'run-${DateTime.now().microsecondsSinceEpoch}';
  try {
    final request = http.Request('POST', Uri.parse('$serverUrl/v1/agui'))
      ..headers['Content-Type'] = 'application/json'
      ..body = jsonEncode({
        'threadId': threadId,
        'runId': runId,
        'state': <String, dynamic>{},
        'tools': <dynamic>[],
        'context': <dynamic>[],
        'messages': [
          {'id': '$runId-u', 'role': 'user', 'content': question}
        ],
        'forwardedProps': {'sessionId': ?sessionId},
      });
    final response = await own.send(request);
    if (response.statusCode != 200) {
      throw Exception('Request failed (${response.statusCode})');
    }
    // The server writes each event as one "data:" line.
    await for (final line in response.stream.transform(utf8.decoder).transform(const LineSplitter())) {
      final event = parseSseLine(line);
      if (event != null) yield event;
    }
  } finally {
    if (client == null) own.close();
  }
}
