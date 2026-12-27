import 'package:a2ui_core/a2ui_core.dart';
import 'package:a2ui_flutter/a2ui_flutter.dart';
import 'package:material_ui/material_ui.dart';

import 'agui.dart';
import 'catalog.dart';
import 'merchant_chat.dart';

void main() => runApp(MaterialApp(
      title: 'Geo Agents',
      theme: ThemeData(useMaterial3: true, colorSchemeSeed: const Color(0xFF4C8DF6), brightness: Brightness.dark),
      home: const Home(),
    ));

class Turn {
  Turn(this.question);
  final String question;
  final steps = <String>[];
  String? surfaceId;
  String? error;
  bool busy = true;
}

class Home extends StatefulWidget {
  const Home({super.key});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  static const starters = [
    'business: Compare pricing and inventory risks',
    'business: Evaluate supplier terms and delivery capacity',
    'Where are cafes densest in shoreditch?',
    'Worst traffic bottlenecks in westminster?',
    'Find utility pole observations in san francisco',
    'What is reachable within 15 minutes walking from shoreditch?',
    'Which areas can shoreditch and canary wharf cover within 20 minutes by bike?',
    'Compare 5, 10 and 15 minute walks from shoreditch',
    'Where should I open a cafe: shoreditch, westminster or canary wharf?',
    'Plan deliveries with 3 vans from shoreditch and canary wharf to 14 stops',
  ];
  final input = TextEditingController();
  final turns = <Turn>[];
  final surfaces = <String, SurfaceModel<ComponentImplementation>>{};
  final threadId = 'thread-${DateTime.now().millisecondsSinceEpoch}';
  late final processor = MessageProcessor<ComponentImplementation>(
    catalogs: [geoCatalog()],
    onAction: (action) {
      if (action.name == 'ask') ask('${action.context['question']}');
    },
  );
  String? sessionId;

  @override
  void initState() {
    super.initState();
    processor.model.onSurfaceCreated.subscribe((surface) => surfaces[surface.id] = surface);
  }

  @override
  void dispose() {
    processor.dispose();
    input.dispose();
    super.dispose();
  }

  Future<void> ask(String question) async {
    if (question.trim().length < 3) return;
    final turn = Turn(question.trim());
    setState(() => turns.insert(0, turn));
    try {
      await for (final event in runAgent(turn.question, threadId: threadId, sessionId: sessionId)) {
        if (!mounted) return;
        setState(() {
          switch (event['type']) {
            case 'STEP_STARTED':
              turn.steps.add('${event['stepName']}');
            case 'CUSTOM' when event['name'] == 'geo.session':
              sessionId = (event['value'] as Map)['sessionId'] as String?;
            case 'ACTIVITY_SNAPSHOT' when event['activityType'] == 'a2ui-surface':
              final operations = ((event['content'] as Map)['a2ui_operations'] as List).cast<Map<String, dynamic>>();
              processor.processMessages(operations);
              turn.surfaceId = (operations.first['createSurface'] as Map)['surfaceId'] as String;
            case 'RUN_ERROR':
              turn.error = '${event['message']}';
          }
        });
      }
    } catch (error) {
      turn.error = '$error';
    }
    if (mounted) setState(() => turn.busy = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('MerchantVerse AI'), actions: [
          TextButton(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const MerchantChat())),
            child: const Text('Specialists'),
          ),
        ]),
        body: SafeArea(
          child: Column(children: [
            Expanded(
              child: ListView(padding: const EdgeInsets.all(12), children: [
                if (turns.isEmpty)
                  for (final s in starters)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: OutlinedButton(onPressed: () => ask(s), child: Text(s)),
                    ),
                for (final turn in turns)
                  Card(
                    key: ObjectKey(turn),
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                        Text(turn.question, style: Theme.of(context).textTheme.titleMedium),
                        Text(turn.steps.join(' · '), style: Theme.of(context).textTheme.bodySmall),
                        if (turn.busy) const LinearProgressIndicator(),
                        if (surfaces[turn.surfaceId] case final surface?) A2uiSurface(surface: surface),
                        if (turn.error case final error?) Text(error),
                      ]),
                    ),
                  ),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: TextField(
                controller: input,
                maxLength: 500,
                decoration: const InputDecoration(labelText: 'Ask about places, traffic or street assets'),
                onSubmitted: (value) {
                  input.clear();
                  ask(value);
                },
              ),
            ),
          ]),
        ),
      );
}
