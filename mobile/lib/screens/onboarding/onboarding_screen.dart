// First-run setup (frontend/src/pages/onboarding/OnboardingPage.tsx): stream (grades 11-12), subjects, exam date.
// Each step is saved as it is finished; the last save also sets the daily goal to its default (changed later in
// Profile) and marks onboarding done on the backend. A student not yet on Telegram is then offered the bot once.
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../api/models.dart';
import '../../state/session.dart';
import '../../ui/brand_logos.dart';
import '../../ui/promo_buttons.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({super.key});
  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  late final Session session = context.read<Session>();
  StreamSubjects? streams;
  bool streamsFailed = false;
  Profile? finished; // set after the last save when the Telegram offer is shown; Not now hands it to the session
  int step = 0;
  String? stream;
  final Set<String> subjects = {};
  DateTime? examDate;
  int goal = 30;
  bool busy = false;
  String? error;

  List<String> get steps => [if (session.grade >= 11) 'stream', 'subjects', 'exam'];

  /// Only subjects the subjects step shows are saved: one picked before the student went back and changed stream
  /// (Biology, then Social Science) has no row to untick it, and the backend refuses it.
  List<String> get chosen {
    final visible = (streams?.forStream(stream) ?? const <String>[]).toSet();
    return subjects.where(visible.contains).toList();
  }

  @override
  void initState() {
    super.initState();
    final p = session.profile;
    stream = p?.stream;
    subjects.addAll(p?.subjectsSelected ?? const []);
    examDate = p?.examDate == null ? null : DateTime.tryParse(p!.examDate!);
    goal = p?.dailyGoalMinutes ?? 30;
    _loadStreams();
  }

  Future<void> _loadStreams() async {
    setState(() => streamsFailed = false);
    try {
      final s = await session.api.auth.streams();
      if (mounted) setState(() => streams = s);
    } catch (_) {
      if (mounted) setState(() => streamsFailed = true);
    }
  }

  Future<void> _save(Json fields) async {
    setState(() => (busy = true, error = null));
    try {
      final p = await session.api.auth.updateMe(fields);
      if (step + 1 < steps.length) {
        setState(() => step++);
      } else if (!p.telegramLinked) {
        setState(() => finished = p);
      } else {
        session.setProfile(p); // onboarding_completed is now true: the router leaves this screen
      }
    } catch (e) {
      setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (finished != null) return _telegramOffer(finished!);
    final current = steps[step];
    // Android Back on step 2 or later goes to the step before, as the arrow on screen does, instead of closing the app.
    return PopScope(
      canPop: step == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && step > 0) setState(() => step--);
      },
      child: Scaffold(
      backgroundColor: Colors.white,
      appBar: AppBar(
        leading: step == 0 ? null : IconButton(icon: const Icon(Icons.arrow_back), onPressed: () => setState(() => step--)),
        title: LinearProgressIndicator(value: (step + 1) / steps.length, borderRadius: BorderRadius.circular(4)),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Expanded(child: _body(current)),
            if (error != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(error!, style: const TextStyle(color: bad))),
            FilledButton(
              onPressed: busy || !_canContinue(current) ? null : () => _save(_fields(current)),
              child: Text(busy ? 'Saving…' : step + 1 == steps.length ? 'Start practising' : 'Continue'),
            ),
          ]),
        ),
      ),
    ));
  }

  /// Optional, after the last step: the bot sends daily questions and password reset codes.
  Widget _telegramOffer(Profile p) => Scaffold(
        backgroundColor: Colors.white,
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const Spacer(),
              const Center(child: TelegramLogo(size: 64)),
              const SizedBox(height: 16),
              const Text('Get daily questions on Telegram', textAlign: TextAlign.center, style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
              const SizedBox(height: 8),
              const Text('Our Telegram bot sends you a question every day and your password reset code if you forget it.',
                  textAlign: TextAlign.center, style: TextStyle(fontSize: 16, color: muted)),
              const SizedBox(height: 24),
              const PromoButton.connectBot(),
              const Spacer(),
              FilledButton(onPressed: () => session.setProfile(p), child: const Text('Start practising')),
            ]),
          ),
        ),
      );

  bool _canContinue(String s) => switch (s) {
        'stream' => stream != null,
        'subjects' => chosen.isNotEmpty,
        _ => true,
      };

  Json _fields(String s) => switch (s) {
        'stream' => {'stream': stream},
        'subjects' => {'subjects_selected': chosen},
        _ => {
            'daily_goal_minutes': goal,
            if (examDate != null) 'exam_date': examDate!.toIso8601String().substring(0, 10),
          },
      };

  Widget _title(String t, String sub) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(t, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text(sub, style: const TextStyle(color: muted, fontSize: 15)),
        const SizedBox(height: 20),
      ]);

  Widget _choice(String label, bool on, VoidCallback tap, {String? sub}) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Material(
          color: on ? brandSoft : Colors.white,
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14), side: BorderSide(color: on ? brand : const Color(0xFFE4E4E7), width: 1.5)),
          child: InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: tap,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(label, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                    if (sub != null) Text(sub, style: const TextStyle(color: muted, fontSize: 14)),
                  ]),
                ),
                Icon(on ? Icons.check_circle : Icons.circle_outlined, color: on ? brand : muted),
              ]),
            ),
          ),
        ),
      );

  Widget _body(String s) {
    switch (s) {
      case 'stream':
        return ListView(children: [
          _title("What's your stream?", 'Are you in Natural Science or Social Science?'),
          _choice('Natural Science', stream == 'natural_science', () => setState(() => stream = 'natural_science'),
              sub: 'Biology, Chemistry, Physics, Mathematics…'),
          _choice('Social Science', stream == 'social_science', () => setState(() => stream = 'social_science'),
              sub: 'Economics, Geography, History, Mathematics…'),
        ]);
      case 'subjects':
        final all = (streams?.forStream(stream) ?? const <String>[]).toList()..sort();
        return ListView(children: [
          _title('Which subjects?', 'Choose the subjects you are preparing for.'),
          if (streamsFailed)
            ErrorState('No connection. Check your internet and try again.', onRetry: _loadStreams)
          else if (streams == null)
            const Center(child: CircularProgressIndicator()),
          for (final sub in all)
            _choice(prettySubject(sub), subjects.contains(sub),
                () => setState(() => subjects.contains(sub) ? subjects.remove(sub) : subjects.add(sub))),
        ]);
      default:
        return ListView(children: [
          _title('When is your exam?', 'We plan your weeks around it. You can change it later in Profile.'),
          OutlinedButton.icon(
            icon: const Icon(Icons.event),
            label: Text(examDate == null ? 'Pick a date' : MaterialLocalizations.of(context).formatMediumDate(examDate!)),
            onPressed: () async {
              final now = DateTime.now();
              final d = await showDatePicker(
                  context: context, firstDate: now, lastDate: DateTime(now.year + 2), initialDate: examDate ?? now.add(const Duration(days: 120)));
              if (d != null) setState(() => examDate = d);
            },
          ),
          const SizedBox(height: 8),
          const Text("Not sure yet? Continue and set it later in your profile.", style: TextStyle(color: muted)),
        ]);
    }
  }
}
