// Grade 12 exam practice (frontend/src/pages/esslce/*): section (ESSLCE, model or pilot exams) -> subjects -> how to
// practice -> papers -> cover -> session (practice with instant feedback, a full mock exam graded at the end, or a
// diagnostic) -> summary. Every screen below the section list carries its kind, so the sections are never mixed.
// Topic practice pools questions from every paper of the section.
import 'dart:async';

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
String _enc(String s) => Uri.encodeComponent(s);

/// The Exams tab: one card per section.
class ExamSectionsScreen extends StatelessWidget {
  const ExamSectionsScreen({super.key});
  static const icons = {'national': Icons.school, 'model': Icons.assignment_outlined, 'pilot': Icons.science_outlined};

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Grade 12 exams')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          for (final kind in examSectionLabels.keys)
            ListTileCard(
              leading: CircleAvatar(backgroundColor: brandSoft, child: Icon(icons[kind], color: brandDark, size: 22)),
              title: examSectionLabels[kind]!,
              subtitle: examSectionDescriptions[kind],
              onTap: () => context.push(examPath(kind)),
            ),
        ]),
      );
}

class EsslceSubjectsScreen extends StatelessWidget {
  const EsslceSubjectsScreen({super.key, required this.kind});
  final String kind;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(examSectionLabels[kind]!)),
        body: Loader<List<SubjectCount>>(
          load: () => _api(context).esslce.subjects(kind),
          builder: (context, subjects, _) => subjects.isEmpty
              ? EmptyState('No ${examSectionLabels[kind]!.toLowerCase()} ready yet', icon: Icons.school_outlined)
              : ListView(padding: const EdgeInsets.all(16), children: [
                  Text(examSectionDescriptions[kind]!, style: const TextStyle(color: muted)),
                  const SizedBox(height: 14),
                  for (final s in subjects)
                    ListTileCard(
                      leading: _SubjectIcon(s.subject),
                      title: prettySubject(s.subject),
                      subtitle: '${s.questions} questions',
                      onTap: () => context.push(examPath(kind, s.subject)),
                    ),
                ]),
        ),
      );
}

class _SubjectIcon extends StatelessWidget {
  const _SubjectIcon(this.subject);
  final String subject;
  static const icons = {
    'biology': Icons.biotech,
    'chemistry': Icons.science,
    'physics': Icons.bolt,
    'mathematics': Icons.functions,
    'english': Icons.translate,
    'geography': Icons.public,
    'history': Icons.account_balance,
    'economics': Icons.trending_up,
    'civics': Icons.gavel,
    'scholastic_aptitude_test': Icons.psychology,
  };
  @override
  Widget build(BuildContext context) => CircleAvatar(
      backgroundColor: brandSoft, child: Icon(icons[subject] ?? Icons.menu_book, color: brandDark, size: 22));
}

class EsslceModeScreen extends StatelessWidget {
  const EsslceModeScreen({super.key, required this.kind, required this.subject});
  final String kind;
  final String subject;

  @override
  Widget build(BuildContext context) {
    final base = examPath(kind, subject);
    return Scaffold(
      appBar: AppBar(title: Text(prettySubject(subject))),
      body: Loader<EsslceProgress>(
        load: () => _api(context).esslce.progress(kind, subject),
        builder: (context, p, _) => ListView(padding: const EdgeInsets.all(16), children: [
          if (p.attempted > 0)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Text('${p.correct}/${p.attempted} correct so far', style: const TextStyle(color: muted)),
            ),
          ListTileCard(
            leading: const Icon(Icons.checklist, color: brand),
            title: 'Practice',
            subtitle: 'One question at a time, with the answer and explanation right away.',
            onTap: () => context.push('$base/session?mode=practice'),
          ),
          if (p.attempted > p.correct)
            ListTileCard(
              leading: const Icon(Icons.trending_down, color: bad),
              title: 'Review what you got wrong',
              subtitle: 'Questions you missed before.',
              onTap: () => context.push('$base/session?mode=practice&incorrectOnly=1'),
            ),
          ListTileCard(
            leading: const Icon(Icons.layers_outlined, color: brand),
            title: 'Practice by topic',
            subtitle: 'Pick a unit, then practice its questions from every paper in this section.',
            onTap: () => context.push('$base/units'),
          ),
          ListTileCard(
            leading: const Icon(Icons.assignment_outlined, color: brand),
            title: 'Mock exam',
            subtitle: 'A full paper, timed, with results at the end.',
            onTap: () => context.push('$base/papers'),
          ),
          ListTileCard(
            leading: const Icon(Icons.track_changes, color: accent),
            title: 'Diagnostic test',
            subtitle: 'A short test across topics to see where you stand.',
            onTap: () => context.push('$base/session?mode=diagnostic'),
          ),
          if (p.units.isNotEmpty) ...[
            const SectionTitle('YOUR TOPICS'),
            for (final u in p.units)
              _AccuracyRow(
                label: u['unit'] as String,
                accuracy: (u['accuracy'] as num).toDouble(),
                onTap: () => context.push('$base/session?mode=practice&unit=${_enc(u['unit'] as String)}&grade=${u['grade']}'),
              ),
          ],
          if (p.skills.isNotEmpty) ...[
            const SectionTitle('YOUR SKILLS'),
            for (final s in p.skills)
              _AccuracyRow(
                label: s['skill'] as String,
                accuracy: (s['accuracy'] as num).toDouble(),
                onTap: () => context.push('$base/session?mode=practice&skill=${_enc(s['skill'] as String)}'),
              ),
          ],
        ]),
      ),
    );
  }
}

class _AccuracyRow extends StatelessWidget {
  const _AccuracyRow({required this.label, required this.accuracy, required this.onTap});
  final String label;
  final double accuracy;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) {
    final color = accuracy >= 0.7 ? good : accuracy >= 0.4 ? accent : bad;
    return ListTileCard(
      title: label,
      trailing: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(color: color.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(20)),
        child: Text(percent(accuracy), style: TextStyle(color: color, fontWeight: FontWeight.w700)),
      ),
      onTap: onTap,
    );
  }
}

/// The full papers of one subject in one section, for a timed mock exam.
class EsslcePapersScreen extends StatelessWidget {
  const EsslcePapersScreen({super.key, required this.kind, required this.subject});
  final String kind;
  final String subject;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('${prettySubject(subject)} papers')),
        body: Loader<List<EsslcePaper>>(
          load: () => _api(context).esslce.papers(kind, subject),
          builder: (context, papers, _) => papers.isEmpty
              ? const EmptyState('No papers ready for a mock exam yet', icon: Icons.description_outlined)
              : ListView(padding: const EdgeInsets.all(16), children: [
                  for (final p in papers)
                    ListTileCard(
                      title: p.title,
                      subtitle: [
                        '${p.readyForStudents} questions',
                        if (p.durationMinutes != null) '${p.durationMinutes} min',
                      ].join(' · '),
                      onTap: () => context.push(examPath(kind, subject, '/start?paperId=${p.id}')),
                    ),
                ]),
        ),
      );
}

class EsslceCoverScreen extends StatelessWidget {
  const EsslceCoverScreen({super.key, required this.kind, required this.subject, required this.paperId});
  final String kind;
  final String subject;
  final int paperId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Mock exam')),
        body: Loader<(EsslceCover, int?)>(
          load: () async {
            final api = _api(context);
            final cover = await api.esslce.cover(paperId);
            final papers = await api.esslce.papers(kind, subject);
            return (cover, papers.where((p) => p.id == paperId).firstOrNull?.durationMinutes);
          },
          builder: (context, data, _) {
            final (cover, minutes) = data;
            return ListView(padding: const EdgeInsets.all(20), children: [
              Text(cover.title, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
              const SizedBox(height: 12),
              Wrap(spacing: 8, children: [
                Chip(label: Text('${cover.itemCount} questions')),
                if (minutes != null) Chip(avatar: const Icon(Icons.timer_outlined, size: 18), label: Text('$minutes minutes')),
              ]),
              if (cover.sections.isNotEmpty) ...[
                const SectionTitle('SECTIONS'),
                for (final s in cover.sections)
                  Padding(padding: const EdgeInsets.only(bottom: 6), child: Text('• $s', style: const TextStyle(height: 1.4))),
              ],
              const SizedBox(height: 16),
              const Text('Answer every question, then submit to see your score and every answer with its explanation.',
                  style: TextStyle(color: muted)),
              const SizedBox(height: 20),
              FilledButton(
                onPressed: () => context.pushReplacement(
                    examPath(kind, subject, '/session?mode=exam&paperId=$paperId${minutes != null ? '&minutes=$minutes' : ''}')),
                child: const Text('Start exam'),
              ),
            ]);
          },
        ),
      );
}

class EsslceUnitsScreen extends StatelessWidget {
  const EsslceUnitsScreen({super.key, required this.kind, required this.subject});
  final String kind;
  final String subject;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('${prettySubject(subject)} topics')),
        body: Loader<(List<EsslceUnit>, List<SubjectCount>)>(
          load: () async {
            final api = _api(context);
            return (await api.esslce.units(kind, subject), await api.esslce.skills(kind, subject));
          },
          builder: (context, data, _) {
            final (units, skills) = data;
            if (units.isEmpty && skills.isEmpty) return const EmptyState('No topics ready for practice yet', icon: Icons.layers_outlined);
            final base = examPath(kind, subject, '/session?mode=practice');
            final byGrade = <int, List<EsslceUnit>>{};
            for (final u in units) {
              byGrade.putIfAbsent(u.grade, () => []).add(u);
            }
            return ListView(padding: const EdgeInsets.all(16), children: [
              for (final g in byGrade.keys.toList()..sort()) ...[
                SectionTitle('GRADE $g'),
                for (final u in byGrade[g]!)
                  ListTileCard(
                    title: u.unit,
                    subtitle: '${u.questions} questions',
                    onTap: () => context.push('$base&unit=${_enc(u.unit)}&grade=${u.grade}'),
                  ),
              ],
              if (skills.isNotEmpty) ...[
                const SectionTitle('SKILLS'),
                for (final s in skills)
                  ListTileCard(
                    title: s.subject,
                    subtitle: '${s.questions} questions',
                    onTap: () => context.push('$base&skill=${_enc(s.subject)}'),
                  ),
              ],
            ]);
          },
        ),
      );
}

/// One graded answer, carried to the summary screen.
class SessionResult {
  SessionResult(this.question, this.chosen, this.answer);
  final EsslceQuestion question;
  final int chosen;
  final EsslceAnswer answer;
}

class EsslceSessionScreen extends StatefulWidget {
  const EsslceSessionScreen({super.key, required this.kind, required this.subject, required this.params});
  final String kind;
  final String subject;
  final Map<String, String> params;

  @override
  State<EsslceSessionScreen> createState() => _EsslceSessionScreenState();
}

class _EsslceSessionScreenState extends State<EsslceSessionScreen> {
  late final EshApi api = _api(context);
  String get mode => widget.params['mode'] ?? 'practice';
  bool get practice => mode == 'practice';
  int? get paperId => int.tryParse(widget.params['paperId'] ?? '');

  List<EsslceQuestion>? questions;
  String? error;
  int index = 0;
  bool busy = false;
  int? chosen; // practice: the answered choice
  EsslceAnswer? feedback; // practice
  final Map<int, int> picks = {}; // exam/diagnostic: question index -> choice
  final Map<int, SessionResult> results = {}; // question id -> graded answer
  Timer? timer;
  Duration? left;

  @override
  void initState() {
    super.initState();
    _load();
    final minutes = int.tryParse(widget.params['minutes'] ?? '');
    if (mode == 'exam' && minutes != null) {
      left = Duration(minutes: minutes);
      timer = Timer.periodic(const Duration(seconds: 1), (_) {
        if (!mounted) return;
        setState(() => left = left! - const Duration(seconds: 1));
        if (left! <= Duration.zero) {
          timer?.cancel();
          _finish(timeUp: true);
        }
      });
    }
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    final p = widget.params;
    try {
      final qs = mode == 'diagnostic'
          ? await api.esslce.diagnostic(widget.kind, widget.subject)
          : await api.esslce.next(widget.kind, {
              'subject': widget.subject,
              if (paperId != null) 'paper_id': paperId,
              if (paperId == null) ...{
                'incorrect_only': p['incorrectOnly'] == '1',
                'review_due': p['review'] == '1',
                if (p['unit'] != null) 'unit': p['unit'],
                if (p['skill'] != null) 'skill': p['skill'],
                if (p['grade'] != null) 'grade': int.parse(p['grade']!),
                'count': 10,
              },
            });
      setState(() => questions = qs);
    } catch (e) {
      setState(() => error = errorMessage(e));
    }
  }

  Future<void> _choose(int i) async {
    final q = questions![index];
    setState(() {
      busy = true;
      if (practice) {
        chosen = i;
      } else {
        picks[index] = i;
      }
    });
    try {
      final res = await api.esslce.answer(q.id, i, mode);
      results[q.id] = SessionResult(q, i, res);
      setState(() {
        if (practice) {
          feedback = res;
        } else if (index + 1 < questions!.length) {
          index++;
        }
      });
    } catch (e) {
      if (mounted) showSnack(context, errorMessage(e));
      setState(() {
        if (practice) chosen = null;
      });
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void _next() {
    if (index + 1 < questions!.length) {
      setState(() => (index++, chosen = null, feedback = null));
    } else {
      _finish();
    }
  }

  Future<void> _submit() async {
    final unanswered = questions!.length - picks.length;
    if (unanswered > 0) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('Submit the exam?'),
          content: Text('$unanswered question(s) are still unanswered.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Keep going')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Submit')),
          ],
        ),
      );
      if (ok != true) return;
    }
    _finish();
  }

  void _finish({bool timeUp = false}) {
    timer?.cancel();
    final ordered = [for (final q in questions!) if (results[q.id] != null) results[q.id]!];
    context.pushReplacement(examPath(widget.kind, widget.subject, '/summary'),
        extra: {'mode': mode, 'results': ordered, 'timeUp': timeUp});
  }

  String _clock(Duration d) =>
      '${d.inHours > 0 ? '${d.inHours}:' : ''}${(d.inMinutes % 60).toString().padLeft(2, '0')}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final qs = questions;
    return Scaffold(
      appBar: AppBar(
        title: Text(prettySubject(widget.subject)),
        actions: [
          if (left != null)
            Center(
              child: Padding(
                padding: const EdgeInsets.only(right: 8),
                child: Text(_clock(left!), style: TextStyle(fontWeight: FontWeight.w700, color: left!.inMinutes < 5 ? bad : ink)),
              ),
            ),
          if (qs != null && qs.isNotEmpty)
            Center(child: Padding(padding: const EdgeInsets.only(right: 16), child: Text('${index + 1} / ${qs.length}'))),
        ],
      ),
      body: error != null
          ? ErrorState(error!, onRetry: () {
              setState(() => error = null);
              _load();
            })
          : qs == null
              ? const Center(child: CircularProgressIndicator())
              : qs.isEmpty
                  ? const EmptyState('No questions available for this selection', icon: Icons.check_circle_outline)
                  : _question(qs[index]),
      bottomNavigationBar: qs == null || qs.isEmpty ? null : _bottomBar(qs),
    );
  }

  Widget _question(EsslceQuestion q) {
    final topic = widget.params['unit'] ?? widget.params['skill'];
    return ListView(
      key: ValueKey(q.id),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
      children: [
        if (topic != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text('Practicing: $topic', style: const TextStyle(color: muted))),
        Text('${q.paperTitle} · Question ${q.itemNo}', style: const TextStyle(color: muted, fontSize: 12.5)),
        const SizedBox(height: 8),
        if (q.passageText != null) ...[PassageCard(text: q.passageText!, title: q.passageTitle), const SizedBox(height: 10)],
        if (q.section != null && q.passageText == null) ...[SectionNote(q.section!), const SizedBox(height: 10)],
        MathText(q.stem, style: const TextStyle(fontSize: 17, height: 1.45, color: ink, fontWeight: FontWeight.w500)),
        if (q.diagramImageBase64 != null) ...[const SizedBox(height: 10), PageImage(q.diagramImageBase64!)],
        const SizedBox(height: 14),
        OptionList(
          options: q.options,
          chosen: practice ? chosen : null,
          correct: practice ? feedback?.correctIndices : null,
          selected: practice ? (feedback == null ? chosen : null) : picks[index],
          onChoose: busy || (practice && feedback != null) ? null : _choose,
        ),
        if (practice && feedback != null) ..._feedback(q, feedback!),
      ],
    );
  }

  List<Widget> _feedback(EsslceQuestion q, EsslceAnswer f) => [
        const SizedBox(height: 6),
        Row(children: [
          Icon(f.isCorrect ? Icons.check_circle : Icons.cancel, color: f.isCorrect ? good : bad),
          const SizedBox(width: 8),
          Text(f.isCorrect ? 'Correct!' : 'Not quite', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: f.isCorrect ? good : bad)),
        ]),
        const SizedBox(height: 10),
        if (f.answerNote != null) ...[PrintedIssueNote(f.answerNote!), const SizedBox(height: 10)],
        if (!f.isCorrect && chosen != null && !f.correctIndices.contains(chosen)) ...[
          WhyWrongNote(
            key: ValueKey('ww${q.id}-$chosen'),
            chosenIndex: chosen!,
            initial: f.whyWrong,
            autoLoad: true,
            load: () => api.esslce.whyWrong(q.id, chosen!),
          ),
          const SizedBox(height: 10),
        ],
        ExplanationCard(text: f.explanation, imageBase64: f.explanationImageBase64, quote: f.supportingQuote),
        const SizedBox(height: 10),
        ElaboratePanel(key: ValueKey('el${q.id}'), questionId: q.id),
        const SizedBox(height: 8),
        AskChatPanel(key: ValueKey('ask${q.id}'), questionId: q.id),
      ];

  Widget _bottomBar(List<EsslceQuestion> qs) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
          child: practice
              ? FilledButton(
                  onPressed: feedback == null ? null : _next,
                  child: Text(index + 1 < qs.length ? 'Next question' : 'Finish'),
                )
              : Row(children: [
                  IconButton.outlined(onPressed: index == 0 ? null : () => setState(() => index--), icon: const Icon(Icons.chevron_left)),
                  const SizedBox(width: 8),
                  IconButton.outlined(
                      onPressed: index + 1 >= qs.length ? null : () => setState(() => index++), icon: const Icon(Icons.chevron_right)),
                  const SizedBox(width: 8),
                  IconButton.outlined(onPressed: () => _jump(qs), icon: const Icon(Icons.grid_view)),
                  const SizedBox(width: 12),
                  Expanded(child: FilledButton(onPressed: busy ? null : _submit, child: Text('Submit (${picks.length}/${qs.length})'))),
                ]),
        ),
      );

  void _jump(List<EsslceQuestion> qs) => showModalBottomSheet(
        context: context,
        builder: (c) => GridView.count(
          crossAxisCount: 6,
          padding: const EdgeInsets.all(16),
          mainAxisSpacing: 8,
          crossAxisSpacing: 8,
          children: [
            for (var i = 0; i < qs.length; i++)
              InkWell(
                onTap: () {
                  setState(() => index = i);
                  Navigator.pop(c);
                },
                child: Container(
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: picks.containsKey(i) ? brand : Colors.white,
                    border: Border.all(color: i == index ? ink : const Color(0xFFE4E4E7), width: i == index ? 2 : 1),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text('${i + 1}', style: TextStyle(color: picks.containsKey(i) ? Colors.white : ink, fontWeight: FontWeight.w600)),
                ),
              ),
          ],
        ),
      );
}

class EsslceSummaryScreen extends StatelessWidget {
  const EsslceSummaryScreen({super.key, required this.kind, required this.subject, required this.data});
  final String kind;
  final String subject;
  final Map<String, dynamic>? data;

  @override
  Widget build(BuildContext context) {
    final results = (data?['results'] as List<SessionResult>?) ?? const [];
    final mode = data?['mode'] as String? ?? 'practice';
    final correct = results.where((r) => r.answer.isCorrect).length;
    final pct = results.isEmpty ? 0 : (100 * correct / results.length).round();
    final api = _api(context);
    return Scaffold(
      appBar: AppBar(title: Text(prettySubject(subject)), automaticallyImplyLeading: false),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(children: [
              if (data?['timeUp'] == true) const Text("Time's up", style: TextStyle(color: bad, fontWeight: FontWeight.w700)),
              Text('$correct / ${results.length}', style: const TextStyle(fontSize: 40, fontWeight: FontWeight.w800, color: brandDark)),
              Text('${mode == 'diagnostic' ? 'Diagnostic test' : mode == 'exam' ? 'Mock exam' : 'Practice'} complete · $pct%',
                  style: const TextStyle(color: muted)),
              const SizedBox(height: 12),
              LinearProgressIndicator(value: pct / 100, minHeight: 8, borderRadius: BorderRadius.circular(8)),
            ]),
          ),
        ),
        if (mode == 'diagnostic')
          const Padding(
            padding: EdgeInsets.only(top: 12),
            child: Text('This is a quick baseline across topics. Use Practice to build a real picture of each unit.',
                style: TextStyle(color: muted)),
          ),
        if (mode != 'practice') ...[
          const SectionTitle('YOUR ANSWERS'),
          for (final r in results)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Card(
                child: ExpansionTile(
                  shape: const Border(),
                  leading: Icon(r.answer.isCorrect ? Icons.check_circle : Icons.cancel, color: r.answer.isCorrect ? good : bad),
                  title: Text('Question ${r.question.itemNo}'),
                  subtitle: Text(unescapeText(r.question.stem.split('\n').first), maxLines: 1, overflow: TextOverflow.ellipsis),
                  childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 14),
                  children: [
                    MathText(r.question.stem),
                    const SizedBox(height: 10),
                    OptionList(options: r.question.options, chosen: r.chosen, correct: r.answer.correctIndices),
                    if (r.answer.answerNote != null) PrintedIssueNote(r.answer.answerNote!),
                    if (!r.answer.isCorrect && !r.answer.correctIndices.contains(r.chosen)) ...[
                      const SizedBox(height: 8),
                      WhyWrongNote(chosenIndex: r.chosen, initial: r.answer.whyWrong, load: () => api.esslce.whyWrong(r.question.id, r.chosen)),
                    ],
                    const SizedBox(height: 8),
                    ExplanationCard(text: r.answer.explanation, imageBase64: r.answer.explanationImageBase64, quote: r.answer.supportingQuote),
                  ],
                ),
              ),
            ),
        ],
        const SizedBox(height: 12),
        FilledButton(onPressed: () => context.go(examPath(kind, subject)), child: const Text('Done')),
      ]),
    );
  }
}

/// "Explain more": a deeper explanation, generated once per question and cached by the backend.
class ElaboratePanel extends StatefulWidget {
  const ElaboratePanel({super.key, required this.questionId});
  final int questionId;
  @override
  State<ElaboratePanel> createState() => _ElaboratePanelState();
}

class _ElaboratePanelState extends State<ElaboratePanel> {
  String state = 'idle';
  Elaboration? data;
  String? error;

  Future<void> _load() async {
    setState(() => state = 'loading');
    try {
      final d = await _api(context).esslce.elaborate(widget.questionId);
      setState(() => (data = d, state = 'done'));
    } catch (e) {
      setState(() => (error = errorMessage(e), state = e is ApiError && e.status == 402 ? 'paywall' : 'error'));
    }
  }

  @override
  Widget build(BuildContext context) {
    if (state == 'idle') {
      return OutlinedButton.icon(onPressed: _load, icon: const Icon(Icons.lightbulb_outline), label: const Text('Explain more'));
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Row(children: [
            Icon(Icons.lightbulb, color: accent, size: 18),
            SizedBox(width: 6),
            Text('Deeper explanation', style: TextStyle(fontWeight: FontWeight.w700)),
          ]),
          const SizedBox(height: 8),
          if (state == 'loading') const LinearProgressIndicator(),
          if (state == 'error') Text(error ?? '', style: const TextStyle(color: bad)),
          if (state == 'paywall') PaywallNote(message: error),
          if (state == 'done' && data != null) ...[
            MathText(data!.content),
            if (data!.contentImageBase64 != null) PageImage(data!.contentImageBase64!),
            if (data!.citation != null)
              Padding(padding: const EdgeInsets.only(top: 8), child: Text(data!.citation!, style: const TextStyle(color: muted, fontSize: 12.5))),
          ],
        ]),
      ),
    );
  }
}

/// "Ask about this question": a short chat about the question on screen. Nothing is kept after the screen closes.
class AskChatPanel extends StatefulWidget {
  const AskChatPanel({super.key, required this.questionId});
  final int questionId;
  @override
  State<AskChatPanel> createState() => _AskChatPanelState();
}

class _AskChatPanelState extends State<AskChatPanel> {
  bool open = false, sending = false;
  final messages = <Json>[];
  final draft = TextEditingController();
  String? error;
  bool paywall = false;

  Future<void> _send() async {
    final text = draft.text.trim();
    if (text.isEmpty) return;
    final history = List<Json>.from(messages);
    setState(() {
      messages.add({'role': 'user', 'content': text});
      sending = true;
      error = null;
    });
    draft.clear();
    try {
      final res = await _api(context).esslce.ask(widget.questionId, text, history);
      setState(() => messages.add({'role': 'assistant', 'content': res['reply'] ?? '', 'image': res['reply_image_base64']}));
    } catch (e) {
      setState(() => (error = errorMessage(e), paywall = e is ApiError && e.status == 402));
    } finally {
      if (mounted) setState(() => sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!open) {
      return OutlinedButton.icon(onPressed: () => setState(() => open = true), icon: const Icon(Icons.chat_bubble_outline), label: const Text('Ask about this question'));
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Text('Ask about this question', style: TextStyle(fontWeight: FontWeight.w700)),
          if (messages.isEmpty)
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text('Ask why an option is wrong, for an example, or another way to think about it.', style: TextStyle(color: muted)),
            ),
          for (final m in messages)
            Align(
              alignment: m['role'] == 'user' ? Alignment.centerRight : Alignment.centerLeft,
              child: Container(
                margin: const EdgeInsets.only(top: 8),
                padding: const EdgeInsets.all(10),
                constraints: const BoxConstraints(maxWidth: 320),
                decoration: BoxDecoration(
                    color: m['role'] == 'user' ? brandSoft : const Color(0xFFF4F4F5), borderRadius: BorderRadius.circular(12)),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  MathText(m['content'] as String, style: const TextStyle(fontSize: 15, height: 1.4, color: ink)),
                  if (m['image'] != null) PageImage(m['image'] as String),
                ]),
              ),
            ),
          if (sending) const Padding(padding: EdgeInsets.only(top: 8), child: LinearProgressIndicator()),
          if (paywall) PaywallNote(message: error) else if (error != null) Text(error!, style: const TextStyle(color: bad)),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(
              child: TextField(
                controller: draft,
                minLines: 1,
                maxLines: 4,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => _send(),
                decoration: const InputDecoration(hintText: 'Type your question'),
              ),
            ),
            IconButton.filled(onPressed: sending ? null : _send, icon: const Icon(Icons.send)),
          ]),
        ]),
      ),
    );
  }
}

/// The free quota is used up (HTTP 402): offer the subscription.
class PaywallNote extends StatelessWidget {
  const PaywallNote({super.key, this.message});
  final String? message;
  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(message ?? 'Subscribe to keep using this.', style: const TextStyle(color: ink)),
        const SizedBox(height: 8),
        FilledButton(onPressed: () => context.push('/subscribe'), child: const Text('Subscribe')),
      ]);
}
