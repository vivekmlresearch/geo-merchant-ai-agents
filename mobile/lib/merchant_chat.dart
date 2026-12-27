import 'package:flutter/foundation.dart';
import 'package:flutter_ai_toolkit/flutter_ai_toolkit.dart' as ai;
import 'package:material_ui/material_ui.dart';

import 'agui.dart';

class MerchantProvider extends ai.LlmProvider with ChangeNotifier {
  final _messages = <ai.ChatMessage>[];
  @override
  Iterable<ai.ChatMessage> get history => List.unmodifiable(_messages);

  @override
  set history(Iterable<ai.ChatMessage> messages) {
    _messages
      ..clear()
      ..addAll(messages);
    notifyListeners();
  }

  @override
  Stream<String> generateStream(String prompt, {Iterable<ai.Attachment> attachments = const []}) async* {
    if (attachments.isNotEmpty) {
      yield 'Business guidance accepts text only. No attachment was sent.';
      return;
    }
    await for (final event in runAgent('business: $prompt', threadId: 'merchant-${DateTime.now().microsecondsSinceEpoch}')) {
      if (event['type'] == 'TEXT_MESSAGE_CONTENT') yield event['delta'] as String;
      if (event['type'] == 'RUN_ERROR') yield event['message'] as String;
    }
  }

  @override
  Stream<String> sendMessageStream(String prompt, {Iterable<ai.Attachment> attachments = const []}) async* {
    final answer = ai.ChatMessage.llm();
    _messages.addAll([ai.ChatMessage.user(prompt, attachments), answer]);
    if (_messages.length > 20) _messages.removeRange(0, _messages.length - 20);
    await for (final text in generateStream(prompt, attachments: attachments)) {
      answer.append(text);
      yield text;
    }
    notifyListeners();
  }
}

class MerchantChat extends StatefulWidget {
  const MerchantChat({super.key});
  @override
  State<MerchantChat> createState() => _MerchantChatState();
}

class _MerchantChatState extends State<MerchantChat> {
  final provider = MerchantProvider();
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Business specialists')),
    body: ai.LlmChatView(provider: provider),
  );

  @override
  void dispose() {
    provider.dispose();
    super.dispose();
  }
}
