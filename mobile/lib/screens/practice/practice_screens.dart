// Textbook practice (frontend/src/pages/practice/*): questions written from the student's own grade's textbooks,
// by unit, with the answer, the textbook quote and its page. Also the mistakes list and progress pages, which switch
// between textbook practice and the Grade 12 exams, as on the web.
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../api/esh_api.dart';
import '../../api/models.dart';
import '../../state/session.dart';
import '../../ui/math_text.dart';
import '../../ui/question_widgets.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

EshApi _api(BuildContext c) => c.read<Session>().api;
int _grade(BuildContext c) => c.read<Session>().grade;
String _enc(String s) => Uri.encodeComponent(s);

class PracticeSubjectsScreen extends StatelessWidget {
  const PracticeSubjectsScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('Textbook questions · Grade ${_grade(context)}')),
        body: Loader<List<SubjectCount>>(
          load: () => _api(context).practice.subjects(_grade(context)),
          builder: (context, subjects, _) => subjects.isEmpty
              ? const EmptyState('No practice questions for your grade yet')
              : ListView(padding: const EdgeInsets.all(16), children: [
                  const Text('Questions from your textbooks, unit by unit.', style: TextStyle(color: muted, fontSize: 15)),
                  const SizedBox(height: 14),
                  for (final s in subjects)
                    ListTileCard(
                      title: prettySubject(s.subject),
                      subtitle: '${s.questions} questions',
                      onTap: () => context.push('/practice/${_enc(s.subject)}'),
                    ),
                ]),
        ),
      );
}

class PracticeUnitsScreen extends StatelessWidget {
  const PracticeUnitsScreen({super.key, required this.subject});
  final String subject;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(prettySubject(subject))),
        body: Loader<List<PracticeUnit>>(
          load: () => _api(context).practice.units(_grade(context), subject),
          builder: (context, units, _) => units.isEmpty
              ? const EmptyState('No questions for this subject yet')
              : ListView(padding: const EdgeInsets.all(16), children: [
            FilledButton.icon(
              onPressed: () => context.push('/practice/${_enc(subject)}/session'),
              icon: const Icon(Icons.shuffle),
              label: const Text('Practise all units (mixed)'),
            ),
            const SectionTitle('Or choose one unit'),
            for (final u in units)
              ListTileCard(
                title: u.unit,
                subtitle: '${u.questions} questions${u.attempts > 0 ? ' · ${percent(u.accuracy)} correct' : ''}',
                onTap: () => context.push('/practice/${_enc(subject)}/session?units=${_enc(u.unit)}'),
              ),
          ]),
        ),
      );
}

class PracticeSessionScreen extends StatefulWidget {
  const PracticeSessionScreen({super.key, required this.subject, this.units});
  final String subject;
  final List<String>? units;
  @override
  State<PracticeSessionScreen> createState() => _PracticeSessionScreenState();
}

class _PracticeSessionScreenState extends State<PracticeSessionScreen> {
  late final EshApi api = _api(context);
  List<PracticeQuestion>? questions;
  String? error;
  int index = 0, correct = 0, answered = 0;
  int? chosen;
  PracticeAnswer? feedback;
  bool busy = false, reported = false;
  bool resting = false; // the short summary card shown after every [summaryEvery] answers
  static const summaryEvery = 10;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final qs = await api.practice.next(_grade(context), widget.subject, count: 5, units: widget.units);
      setState(() => (questions = qs, index = 0, chosen = null, feedback = null));
    } catch (e) {
      setState(() => error = errorMessage(e));
    }
  }

  Future<void> _choose(int i) async {
    setState(() => (busy = true, chosen = i));
    try {
      final f = await api.practice.answer(questions![index].id, i);
      setState(() => (feedback = f, correct += f.isCorrect ? 1 : 0, answered++));
    } catch (e) {
      if (mounted) showSnack(context, errorMessage(e));
      setState(() => chosen = null);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void _next() {
    // a clear stopping point, so the student knows how they are doing and that they may finish
    if (!resting && answered % summaryEvery == 0) return setState(() => resting = true);
    resting = false;
    if (index + 1 < questions!.length) {
      setState(() => (index++, chosen = null, feedback = null, reported = false));
    } else {
      setState(() => questions = null);
      _load(); // the next batch, adapted to what was just answered
    }
  }

  Future<void> _report(PracticeQuestion q) async {
    final reason = await showDialog<String>(
      context: context,
      builder: (c) => SimpleDialog(title: const Text("What's wrong with this question?"), children: [
        for (final r in ['The answer is wrong', 'The question is unclear', 'Two options are correct', 'Other'])
          SimpleDialogOption(onPressed: () => Navigator.pop(c, r), child: Text(r)),
      ]),
    );
    if (reason == null) return;
    await api.practice.report(q.id, reason).catchError((_) {});
    if (mounted) setState(() => reported = true);
  }

  Widget _restCard() => ListView(padding: const EdgeInsets.all(24), children: [
        const Icon(Icons.emoji_events, size: 56, color: accent),
        const SizedBox(height: 12),
        Text('You answered $answered questions.', textAlign: TextAlign.center, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text('$correct correct', textAlign: TextAlign.center, style: const TextStyle(fontSize: 18, color: brandDark, fontWeight: FontWeight.w700)),
        const SizedBox(height: 24),
        FilledButton(onPressed: _next, child: const Text('Keep going')),
        const SizedBox(height: 10),
        OutlinedButton(onPressed: () => Navigator.of(context).maybePop(), child: const Text('Finish')),
      ]);

  @override
  Widget build(BuildContext context) {
    final qs = questions;
    final q = qs == null || qs.isEmpty ? null : qs[index];
    // Every answer is already saved on the server, so leaving needs no warning; the screen it returns to says so.
    return PopScope(
      onPopInvokedWithResult: (didPop, _) {
        if (didPop && answered > 0) showSnack(context, 'Your answers are saved.');
      },
      child: Scaffold(
      appBar: AppBar(title: Text(prettySubject(widget.subject)), actions: [
        if (answered > 0)
          Center(child: Padding(padding: const EdgeInsets.only(right: 16), child: Text('$correct of $answered correct'))),
      ]),
      body: resting
          ? _restCard()
          : error != null
          ? ErrorState(error!, onRetry: () {
              setState(() => error = null);
              _load();
            })
          : qs == null
              ? const Center(child: CircularProgressIndicator())
              : q == null
                  ? const EmptyState('No questions for this selection yet')
                  : ListView(key: ValueKey(q.id), padding: const EdgeInsets.all(16), children: [
                      if (q.unit != null) Text(q.unit!, style: const TextStyle(color: muted, fontSize: 14)),
                      const SizedBox(height: 8),
                      MathText(q.question, style: const TextStyle(fontSize: 17, height: 1.45, color: ink, fontWeight: FontWeight.w500)),
                      const SizedBox(height: 14),
                      OptionList(
                        options: q.options,
                        chosen: chosen,
                        correct: feedback == null ? null : [feedback!.correctIndex],
                        selected: feedback == null ? chosen : null,
                        onChoose: busy || feedback != null ? null : _choose,
                      ),
                      if (feedback != null) ...[
                        Row(children: [
                          Icon(feedback!.isCorrect ? Icons.check_circle : Icons.cancel, color: feedback!.isCorrect ? good : bad),
                          const SizedBox(width: 8),
                          Text(feedback!.isCorrect ? 'Correct!' : 'Not quite',
                              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: feedback!.isCorrect ? good : bad)),
                        ]),
                        const SizedBox(height: 10),
                        if (!feedback!.isCorrect && chosen != null) ...[
                          WhyWrongNote(
                            key: ValueKey('ww${q.id}-$chosen'),
                            chosenIndex: chosen!,
                            initial: feedback!.whyWrong,
                            autoLoad: true,
                            load: () => api.practice.whyWrong(q.id, chosen!),
                          ),
                          const SizedBox(height: 10),
                        ],
                        ExplanationCard(text: feedback!.explanation, quote: feedback!.supportingQuote, source: feedback!.citation),
                        Align(
                          alignment: Alignment.centerLeft,
                          child: TextButton.icon(
                            onPressed: reported ? null : () => _report(q),
                            icon: const Icon(Icons.flag_outlined, size: 18),
                            label: Text(reported ? 'Thanks, we will check it' : 'Report a problem'),
                          ),
                        ),
                      ],
                    ]),
      bottomNavigationBar: feedback == null || resting
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                child: FilledButton(onPressed: _next, child: const Text('Next question')),
              ),
            ),
    ));
  }
}

/// Switches a page between textbook practice and the Grade 12 exams, then a subject.
class _SourcePicker extends StatelessWidget {
  const _SourcePicker({required this.source, required this.onSource, required this.subjects, required this.subject, required this.onSubject});
  final String source;
  final ValueChanged<String> onSource;
  final List<String> subjects;
  final String? subject;
  final ValueChanged<String> onSubject;

  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        // A dropdown, not four side-by-side segments: the words fit on a small screen even with large text.
        // Textbook first, then one entry per exam section (exam kinds are never mixed).
        DropdownButtonFormField<String>(
          initialValue: source,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Questions from'),
          items: const [
            DropdownMenuItem(value: 'practice', child: Text('Textbook')),
            DropdownMenuItem(value: 'national', child: Text('Past national exams')),
            DropdownMenuItem(value: 'model', child: Text('Model exams')),
            DropdownMenuItem(value: 'pilot', child: Text('Pilot exams')),
          ],
          onChanged: (s) => s == null ? null : onSource(s),
        ),
        const SizedBox(height: 10),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            for (final s in subjects)
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(label: Text(prettySubject(s)), selected: s == subject, onSelected: (_) => onSubject(s)),
              ),
          ]),
        ),
      ]);
}

class MistakesScreen extends StatefulWidget {
  const MistakesScreen({super.key});
  @override
  State<MistakesScreen> createState() => _MistakesScreenState();
}

class _MistakesScreenState extends State<MistakesScreen> {
  late final EshApi api = _api(context);
  // 'practice', or an exam section's kind. Grades 9-11 have only textbook questions, so they start there.
  late String source = _grade(context) < 12 ? 'practice' : 'national';
  List<String> subjects = [];
  String? subject;
  Future<List<Object>>? items;
  String? subjectsError; // the subject list did not load: shown with Try again instead of a spinner that never ends

  @override
  void initState() {
    super.initState();
    _subjects();
  }

  Future<void> _subjects() async {
    final grade = _grade(context);
    setState(() => subjectsError = null);
    try {
      final list = source == 'practice' ? await api.practice.subjects(grade) : await api.esslce.subjects(source);
      if (!mounted) return;
      setState(() {
        subjects = list.map((s) => s.subject).toList();
        subject = subjects.isEmpty ? null : subjects.first;
        _items();
      });
    } catch (e) {
      if (mounted) setState(() => subjectsError = errorMessage(e));
    }
  }

  void _items() {
    final s = subject;
    items = s == null
        ? Future.value(const [])
        : source == 'practice'
            ? api.practice.mistakes(_grade(context), s)
            : api.esslce.mistakes(source, s);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('My mistakes')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          _SourcePicker(
            source: source,
            onSource: (s) {
              setState(() {
                source = s;
                subjects = [];
                subject = null;
              });
              _subjects();
            },
            subjects: subjects,
            subject: subject,
            onSubject: (s) => setState(() {
              subject = s;
              _items();
            }),
          ),
          const SizedBox(height: 12),
          if (subjectsError != null)
            ErrorState(subjectsError!, onRetry: _subjects)
          else
          FutureBuilder<List<Object>>(
            future: items,
            builder: (context, snap) {
              if (snap.connectionState != ConnectionState.done) {
                return const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator()));
              }
              if (snap.hasError) return ErrorState(errorMessage(snap.error!), onRetry: () => setState(_items));
              final list = snap.data ?? const [];
              if (list.isEmpty) {
                return const EmptyState('No mistakes yet',
                    icon: Icons.emoji_events_outlined, subtitle: 'Wrong answers from practice will appear here so you can try them again.');
              }
              return Column(children: [
                FilledButton.icon(
                  icon: const Icon(Icons.replay),
                  label: const Text('Practise these again'),
                  onPressed: () => context.push(source == 'practice'
                      ? '/practice/${_enc(subject!)}/session'
                      : examPath(source, subject, '/session?mode=practice&incorrectOnly=1')),
                ),
                const SizedBox(height: 12),
                for (final m in list) m is EsslceMistake ? _esslce(m) : _practice(m as PracticeMistake),
              ]);
            },
          ),
        ]),
      );

  Widget _card(String header, String stem, List<String> options, int chosen, List<int> correct, List<Widget> extra) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(header, style: const TextStyle(color: muted, fontSize: 14)),
              const SizedBox(height: 6),
              MathText(stem),
              const SizedBox(height: 10),
              OptionList(options: options, chosen: chosen, correct: correct),
              ...extra,
            ]),
          ),
        ),
      );

  Widget _esslce(EsslceMistake m) => _card('${m.paperTitle} · Question ${m.itemNo}', m.stem, m.options, m.chosenIndex, m.correctIndices, [
        if (m.passageText != null) PassageCard(text: m.passageText!, title: m.passageTitle),
        if (m.answerNote != null) PrintedIssueNote(m.answerNote!),
        WhyWrongNote(chosenIndex: m.chosenIndex, initial: m.whyWrong, load: () => api.esslce.whyWrong(m.questionId, m.chosenIndex)),
        const SizedBox(height: 8),
        ExplanationCard(text: m.explanation, imageBase64: m.explanationImageBase64),
      ]);

  Widget _practice(PracticeMistake m) => _card(m.unit ?? '', m.question, m.options, m.chosenIndex, [m.correctIndex], [
        WhyWrongNote(chosenIndex: m.chosenIndex, initial: m.whyWrong, load: () => api.practice.whyWrong(m.questionId, m.chosenIndex)),
        const SizedBox(height: 8),
        ExplanationCard(text: m.explanation),
      ]);
}

class ProgressScreen extends StatefulWidget {
  const ProgressScreen({super.key});
  @override
  State<ProgressScreen> createState() => _ProgressScreenState();
}

class _ProgressScreenState extends State<ProgressScreen> {
  late final EshApi api = _api(context);
  // 'practice', or an exam section's kind. Grades 9-11 have only textbook questions, so they start there.
  late String source = _grade(context) < 12 ? 'practice' : 'national';
  List<String> subjects = [];
  String? subject;
  Future<Object?>? data;
  String? subjectsError; // the subject list did not load: shown with Try again instead of a spinner that never ends

  @override
  void initState() {
    super.initState();
    _subjects();
  }

  Future<void> _subjects() async {
    final grade = _grade(context);
    setState(() => subjectsError = null);
    try {
      final list = source == 'practice' ? await api.practice.subjects(grade) : await api.esslce.subjects(source);
      if (!mounted) return;
      setState(() {
        subjects = list.map((s) => s.subject).toList();
        subject = subjects.isEmpty ? null : subjects.first;
        _load();
      });
    } catch (e) {
      if (mounted) setState(() => subjectsError = errorMessage(e));
    }
  }

  void _load() {
    final s = subject;
    data = s == null ? Future.value(null) : source == 'practice' ? api.practice.progress(_grade(context), s) : api.esslce.progress(source, s);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('My progress')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          const ReadinessCard(),
          const SizedBox(height: 16),
          _SourcePicker(
            source: source,
            onSource: (s) {
              setState(() {
                source = s;
                subjects = [];
                subject = null;
              });
              _subjects();
            },
            subjects: subjects,
            subject: subject,
            onSubject: (s) => setState(() {
              subject = s;
              _load();
            }),
          ),
          const SizedBox(height: 12),
          if (subjectsError != null)
            ErrorState(subjectsError!, onRetry: _subjects)
          else
          FutureBuilder<Object?>(
            future: data,
            builder: (context, snap) {
              if (snap.connectionState != ConnectionState.done) {
                return const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator()));
              }
              if (snap.hasError) return ErrorState(errorMessage(snap.error!), onRetry: () => setState(_load));
              final d = snap.data;
              if (d == null) return const EmptyState('Answer some questions to see your progress');
              final (attempts, accuracy, trend, rows) = d is EsslceProgress
                  ? (
                      d.attempted,
                      d.attempted == 0 ? null : d.correct / d.attempted,
                      d.trend,
                      [...d.units.map((u) => (u['unit'] as String, (u['accuracy'] as num).toDouble())),
                       ...d.skills.map((s) => (s['skill'] as String, (s['accuracy'] as num).toDouble()))]
                    )
                  : (
                      (d as PracticeProgress).attempts,
                      d.accuracy,
                      d.trend,
                      d.units.map((u) => (u['unit'] as String, (u['accuracy'] as num).toDouble())).toList()
                    );
              if (attempts == 0) return const EmptyState('Answer some questions to see your progress');
              return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(children: [
                      _Stat('$attempts', 'answered'),
                      _Stat(percent(accuracy), 'correct'),
                    ]),
                  ),
                ),
                if (trend.where((t) => t.accuracy != null).length >= 2) ...[
                  const SectionTitle('Last 7 days'),
                  Card(child: Padding(padding: const EdgeInsets.all(16), child: SizedBox(height: 120, child: TrendChart(trend)))),
                ],
                const SectionTitle('By unit (weakest first)'),
                for (final (label, acc) in rows..sort((a, b) => a.$2.compareTo(b.$2)))
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [Expanded(child: Text(label)), Text(percent(acc), style: const TextStyle(fontWeight: FontWeight.w700))]),
                      const SizedBox(height: 4),
                      LinearProgressIndicator(
                          value: acc, minHeight: 6, borderRadius: BorderRadius.circular(6), color: acc >= 0.7 ? good : acc >= 0.4 ? accent : bad),
                    ]),
                  ),
              ]);
            },
          ),
          const SizedBox(height: 16),
          Card(
            child: ListTile(
              contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
              leading: const Icon(Icons.emoji_events_outlined, color: accent),
              title: const Text('Group practice ranks', style: TextStyle(fontWeight: FontWeight.w600)),
              subtitle: const Text('The best students in our evening practice on Telegram.'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => context.push('/leaderboard'),
            ),
          ),
        ]),
      );
}

class _Stat extends StatelessWidget {
  const _Stat(this.value, this.label);
  final String value, label;
  @override
  Widget build(BuildContext context) => Expanded(
        child: Column(children: [
          Text(value, style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: brandDark)),
          Text(label, style: const TextStyle(color: muted)),
        ]),
      );
}

/// Daily accuracy as a line (days with no answers are skipped).
class TrendChart extends StatelessWidget {
  const TrendChart(this.points, {super.key});
  final List<TrendPoint> points;
  @override
  Widget build(BuildContext context) => CustomPaint(painter: _TrendPainter(points.where((p) => p.accuracy != null).toList()), size: Size.infinite);
}

class _TrendPainter extends CustomPainter {
  _TrendPainter(this.points);
  final List<TrendPoint> points;
  @override
  void paint(Canvas canvas, Size size) {
    final grid = Paint()..color = const Color(0xFFE4E4E7);
    for (final y in [0.0, 0.5, 1.0]) {
      canvas.drawLine(Offset(0, size.height * (1 - y)), Offset(size.width, size.height * (1 - y)), grid);
    }
    if (points.length < 2) return;
    final path = Path();
    for (var i = 0; i < points.length; i++) {
      final o = Offset(size.width * i / (points.length - 1), size.height * (1 - points[i].accuracy!));
      i == 0 ? path.moveTo(o.dx, o.dy) : path.lineTo(o.dx, o.dy);
      canvas.drawCircle(o, 3, Paint()..color = brand);
    }
    canvas.drawPath(path, Paint()
      ..color = brand
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.5);
  }

  @override
  bool shouldRepaint(_TrendPainter old) => old.points != points;
}

/// Projected exam score per subject, from /v1/progress/readiness.
class ReadinessCard extends StatelessWidget {
  const ReadinessCard({super.key});
  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Loader<Readiness>(
            load: () => _api(context).progress.readiness(),
            builder: (context, r, _) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                const Expanded(child: Text('Your expected exam score', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16))),
                if (r.daysLeft != null) Text('${r.daysLeft} days left', style: const TextStyle(color: muted)),
              ]),
              const Text('Based on your answers so far. It gets more accurate as you practise.', style: TextStyle(color: muted, fontSize: 14)),
              const SizedBox(height: 10),
              if (r.subjects.isEmpty) const Text('Practise a few subjects to see your expected score.', style: TextStyle(color: muted, fontSize: 15)),
              for (final s in r.subjects)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(children: [
                    Expanded(child: Text(prettySubject(s.subject))),
                    Text(s.projected == null ? 'Keep practising' : percent(s.projected),
                        style: TextStyle(fontWeight: FontWeight.w700, color: s.projected == null ? muted : ink)),
                  ]),
                ),
            ]),
          ),
        ),
      );
}
