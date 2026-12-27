import 'package:flutter_test/flutter_test.dart';
import 'package:geo_agents/agui.dart';

void main() {
  test('reads AG-UI data lines and ignores the rest', () {
    expect(parseSseLine('data: {"type":"RUN_STARTED"}')?['type'], 'RUN_STARTED');
    expect(parseSseLine(''), isNull);
  });
}
