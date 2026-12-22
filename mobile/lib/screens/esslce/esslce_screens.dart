// Grade 12 exam practice (frontend/src/pages/esslce/*): section (ESSLCE, model or pilot exams) -> subjects -> how to
// practice -> papers -> cover -> session (practice with instant feedback, a full mock exam graded at the end, or a
// diagnostic) -> summary. Every screen below the section list carries its kind, so the sections are never mixed.
// Topic practice pools questions from every paper of the section.
import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../api/esh_api.dart';
import '../../api/models.dart';
import '../../state/session.dart';
import '../../ui/math_text.dart';
import '../../ui/promo_buttons.dart';
import '../../ui/question_widgets.dart';
import '../../ui/theme.dart';
import '../../ui/official_sources.dart';
import '../../ui/widgets.dart';

EshApi _api(BuildContext c) => c.read<Session>().api;
String _enc(String s) => Uri.encodeComponent(s);

/// The Exams tab: one card per section.
class ExamSectionsScreen extends StatelessWidget {
  const ExamSectionsScreen({super.key});
  static const icons = {'national': Icons.school, 'model': Icons.assignment_outlined, 'pilot': Icons.science_outlined};

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Past national exams')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          for (final kind in examSectionLabels.keys)
            ListTileCard(
              leading: CircleAvatar(backgroundColor: brandSoft, child: Icon(icons[kind], color: brandDark, size: 22)),
              title: examSectionLabels[kind]!,
              subtitle: examSectionDescriptions[kind],
              onTap: () => context.push(examPath(kind)),
            ),
          const SizedBox(height: 8),
          const OfficialSourcesCard(),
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
              ? EmptyState('No ${examSectionLabels[kind]!.toLowerCase()} ready yet',
                  icon: Icons.school_outlined, subtitle: 'Try another section of the Exams tab.')
              : ListView(padding: const EdgeInsets.all(16), children: [
                  Text(examSectionDescriptions[kind]!, style: const TextStyle(color: muted, fontSize: 15)),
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
              child: Text('${p.correct} of ${p.attempted} correct so far', style: const TextStyle(color: muted, fontSize: 15)),
            ),
          // the one obvious way in; the other ways are listed under it
          FilledButton.icon(
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(56)),
            onPressed: () => context.push('$base/session?mode=practice'),
            icon: const Icon(Icons.play_arrow),
            label: const Text('Practise'),
          ),
          const Padding(
            padding: EdgeInsets.fromLTRB(2, 6, 2, 0),
            child: Text('One question at a time, with the answer and explanation right away.', style: TextStyle(color: muted, fontSize: 14)),
          ),
          const SectionTitle('Other ways to practise'),
          if (p.attempted > p.correct)
            ListTileCard(
              leading: const Icon(Icons.trending_down, color: bad),
              title: 'Review what you got wrong',
              subtitle: 'Questions you missed before.',
              onTap: () => context.push('$base/session?mode=practice&incorrectOnly=1'),
            ),
          ListTileCard(
            leading: const Icon(Icons.layers_outlined, color: brand),
            title: 'Practise one unit',
            subtitle: 'Choose a unit from your textbook.',
            onTap: () => context.push('$base/units'),
          ),
          ListTileCard(
            leading: const Icon(Icons.assignment_outlined, color: brand),
            title: 'Full exam (timed)',
            subtitle: 'Like the real exam: answer everything, see your score at the end.',
            onTap: () => context.push('$base/papers'),
          ),
          ListTileCard(
            leading: const Icon(Icons.track_changes, color: accent),
            title: 'Quick check',
            subtitle: 'Questions from many topics to find your weak areas.',
            onTap: () => context.push('$base/session?mode=diagnostic'),
          ),
          if (p.units.isNotEmpty) ...[
            const SectionTitle('Your units'),
            for (final u in p.units)
              _AccuracyRow(
                label: u['unit'] as String,
                accuracy: (u['accuracy'] as num).toDouble(),
                onTap: () => context.push('$base/session?mode=practice&unit=${_enc(u['unit'] as String)}&grade=${u['grade']}'),
              ),
          ],
          if (p.skills.isNotEmpty) ...[
            const SectionTitle('Question types'),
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

/// An empty list with a way forward: plain practice on the same subject.
class _TryPractice extends StatelessWidget {
  const _TryPractice(this.title, {required this.kind, required this.subject});
  final String title, kind, subject;
  @override
  Widget build(BuildContext context) => Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          EmptyState(title, icon: Icons.description_outlined, subtitle: 'You can still practise this subject one question at a time.'),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 32),
            child: FilledButton(
                onPressed: () => context.pushReplacement(examPath(kind, subject, '/session?mode=practice')), child: const Text('Try Practice instead')),
          ),
        ]),
      );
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
              ? _TryPractice('No papers ready for a full exam yet', kind: kind, subject: subject)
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
        appBar: AppBar(title: const Text('Full exam')),
        body: Loader<(EsslceCover, int?, SavedExam?)>(
          load: () async {
            final session = context.read<Session>();
            final cover = await session.api.esslce.cover(paperId);
            final papers = await session.api.esslce.papers(kind, subject);
            final saved = await SavedExam.read(session.store, paperId);
            return (cover, papers.where((p) => p.id == paperId).firstOrNull?.durationMinutes, saved);
          },
          builder: (context, data, _) {
            final (cover, minutes, saved) = data;
            final start = examPath(kind, subject, '/session?mode=exam&paperId=$paperId${minutes != null ? '&minutes=$minutes' : ''}');
            return ListView(padding: const EdgeInsets.all(20), children: [
              Text(cover.title, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
              const SizedBox(height: 12),
              Wrap(spacing: 8, children: [
                Chip(label: Text('${cover.itemCount} questions')),
                if (minutes != null) Chip(avatar: const Icon(Icons.timer_outlined, size: 18), label: Text('$minutes minutes')),
              ]),
              if (cover.sections.isNotEmpty) ...[
                const SectionTitle('Sections'),
                for (final s in cover.sections)
                  Padding(padding: const EdgeInsets.only(bottom: 6), child: Text('• $s', style: const TextStyle(height: 1.4))),
              ],
              const SizedBox(height: 16),
              const Text('Answer every question, then submit to see your score and every answer with its explanation.',
                  style: TextStyle(color: ink, fontSize: 15)),
              const SizedBox(height: 6),
              const Text('The timer keeps running until you submit. If you leave the exam, you will not see your score.',
                  style: TextStyle(color: muted, fontSize: 15)),
              const SizedBox(height: 20),
              if (saved != null) ...[
                // an exam left unfinished (the phone closed the app, or the battery ran out)
                FilledButton(
                  onPressed: () => context.pushReplacement('$start&resume=1'),
                  child: Text('Continue your exam (${saved.picks.length} answered)'),
                ),
                const SizedBox(height: 10),
                OutlinedButton(onPressed: () => context.pushReplacement(start), child: const Text('Start again from question 1')),
              ] else
                FilledButton(onPressed: () => context.pushReplacement(start), child: const Text('Start exam')),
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
        appBar: AppBar(title: Text('${prettySubject(subject)} units')),
        body: Loader<(List<EsslceUnit>, List<SubjectCount>)>(
          load: () async {
            final api = _api(context);
            return (await api.esslce.units(kind, subject), await api.esslce.skills(kind, subject));
          },
          builder: (context, data, _) {
            final (units, skills) = data;
            if (units.isEmpty && skills.isEmpty) return _TryPractice('No units ready for practice yet', kind: kind, subject: subject);
            final base = examPath(kind, subject, '/session?mode=practice');
            final byGrade = <int, List<EsslceUnit>>{};
            for (final u in units) {
              byGrade.putIfAbsent(u.grade, () => []).add(u);
            }
            return ListView(padding: const EdgeInsets.all(16), children: [
              for (final g in byGrade.keys.toList()..sort()) ...[
                SectionTitle('Grade $g'),
                for (final u in byGrade[g]!)
                  ListTileCard(
                    title: u.unit,
                    subtitle: '${u.questions} questions',
                    onTap: () => context.push('$base&unit=${_enc(u.unit)}&grade=${u.grade}'),
                  ),
              ],
              if (skills.isNotEmpty) ...[
                const SectionTitle('Question types'),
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

/// A full exam in progress, kept on the phone after every answer, so the exam survives Android closing the app in the
/// background (common on phones with little memory when the student opens the calculator or a message). The end
/// time is kept, not the time left, so the clock is right however long the app was closed.
class SavedExam {
  SavedExam({required this.endsAt, required this.index, required this.picks, required this.answers, required this.flagged});
  final DateTime? endsAt;
  final int index;
  final Map<int, int> picks; // question id -> chosen option
  final Map<int, Json> answers; // question id -> the graded answer the server sent back
  final Set<int> flagged; // question ids marked "check later"

  static String _key(int paperId) => 'esh_exam_$paperId';

  static Future<SavedExam?> read(LocalStore store, int paperId) async {
    final raw = await store.read(_key(paperId));
    if (raw == null) return null;
    try {
      final j = jsonDecode(raw) as Json;
      return SavedExam(
        endsAt: j['ends_at'] == null ? null : DateTime.parse(j['ends_at'] as String),
        index: (j['index'] as num).toInt(),
        picks: {for (final e in (j['picks'] as Json).entries) int.parse(e.key): (e.value as num).toInt()},
        answers: {for (final e in (j['answers'] as Json).entries) int.parse(e.key): e.value as Json},
        flagged: ints(j['flagged']).toSet(),
      );
    } catch (_) {
      return null; // saved by an older app version: start fresh
    }
  }

  Future<void> write(LocalStore store, int paperId) => store.write(
      _key(paperId),
      jsonEncode({
        'ends_at': endsAt?.toIso8601String(),
        'index': index,
        'picks': {for (final e in picks.entries) '${e.key}': e.value},
        'answers': {for (final e in answers.entries) '${e.key}': e.value},
        'flagged': flagged.toList(),
      }));

  static Future<void> clear(LocalStore store, int paperId) => store.write(_key(paperId), null);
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
  final Set<int> flagged = {}; // exam/diagnostic: questions marked to check later
  final Map<int, SessionResult> results = {}; // question id -> graded answer
  DateTime? endsAt; // a timed full exam: when the time runs out
  bool finished = false;

  /// A full exam of one paper is kept on the phone after every answer (SavedExam).
  bool get saves => mode == 'exam' && paperId != null;

  @override
  void initState() {
    super.initState();
    final minutes = int.tryParse(widget.params['minutes'] ?? '');
    if (mode == 'exam' && minutes != null) endsAt = DateTime.now().add(Duration(minutes: minutes));
    _load();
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
      if (saves && mounted) await _restore(qs);
      if (mounted) setState(() => questions = qs);
    } catch (e) {
      if (mounted) setState(() => error = errorMessage(e));
    }
  }

  /// Continue an unfinished exam (?resume=1), or forget an old one when the student starts again.
  Future<void> _restore(List<EsslceQuestion> qs) async {
    final store = context.read<Session>().store;
    final saved = widget.params['resume'] == '1' ? await SavedExam.read(store, paperId!) : null;
    if (saved == null) return SavedExam.clear(store, paperId!);
    final at = {for (var i = 0; i < qs.length; i++) qs[i].id: i};
    for (final e in saved.picks.entries) {
      final i = at[e.key], answer = saved.answers[e.key];
      if (i == null || answer == null) continue;
      picks[i] = e.value;
      results[e.key] = SessionResult(qs[i], e.value, EsslceAnswer(answer));
    }
    flagged.addAll(saved.flagged.map((id) => at[id]).whereType<int>());
    index = saved.index.clamp(0, qs.isEmpty ? 0 : qs.length - 1);
    endsAt = saved.endsAt ?? endsAt;
  }

  void _save() {
    if (!saves || questions == null) return;
    final qs = questions!;
    SavedExam(
      endsAt: endsAt,
      index: index,
      picks: {for (final e in picks.entries) qs[e.key].id: e.value},
      answers: {for (final r in results.values) r.question.id: r.answer.j},
      flagged: flagged.map((i) => qs[i].id).toSet(),
    ).write(context.read<Session>().store, paperId!);
  }

  Future<void> _choose(int i) async {
    final q = questions![index];
    final at = index, before = picks[index];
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
      // exam/diagnostic: the student moves on with Next or the question grid, as in the national online exam
      setState(() {
        if (practice) feedback = res;
      });
      _save();
    } catch (e) {
      if (mounted) showSnack(context, practice ? errorMessage(e) : 'Not saved: ${e is OfflineError ? 'no connection' : errorMessage(e)}. Tap your answer again.');
      setState(() {
        if (practice) {
          chosen = null;
        } else if (before == null) {
          picks.remove(at); // the server never got it: the grid must not show it as answered
        } else {
          picks[at] = before; // the earlier answer is still the one the server has
        }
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
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Submit the exam?'),
        content: Text(unanswered > 0
            ? 'You have not answered $unanswered question${unanswered == 1 ? '' : 's'}. They will count as wrong.'
            : 'You will see your score and every answer.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Keep going')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Submit')),
        ],
      ),
    );
    if (ok == true) _finish();
  }

  /// Android back during an exam asks first: leaving ends the exam without a score. Stay is the filled button.
  Future<void> _confirmLeave() async {
    final leave = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Leave the exam?'),
        content: const Text('The exam ends and you will not see your score. To keep your score, tap Stay, then Submit.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, true), child: const Text('Leave exam')),
          FilledButton(onPressed: () => Navigator.pop(c, false), child: const Text('Stay')),
        ],
      ),
    );
    if (leave == true && mounted) {
      if (saves) SavedExam.clear(context.read<Session>().store, paperId!);
      Navigator.of(context).pop();
    }
  }

  void _finish({bool timeUp = false}) {
    if (finished) return;
    finished = true;
    if (saves) SavedExam.clear(context.read<Session>().store, paperId!);
    final ordered = [for (final q in questions!) if (results[q.id] != null) results[q.id]!];
    context.pushReplacement(examPath(widget.kind, widget.subject, '/summary'),
        extra: {'mode': mode, 'results': ordered, 'total': questions!.length, 'timeUp': timeUp});
  }

  @override
  Widget build(BuildContext context) {
    final qs = questions;
    final inExam = !practice && qs != null && qs.isNotEmpty;
    return PopScope(
      canPop: !inExam,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _confirmLeave();
      },
      child: Scaffold(
      appBar: AppBar(
        title: Text(prettySubject(widget.subject)),
        actions: [
          if (endsAt != null && qs != null && qs.isNotEmpty)
            ExamClock(
              endsAt: endsAt!,
              onTimeUp: () => _finish(timeUp: true),
              onFiveMinutesLeft: () => showSnack(context, '5 minutes left.'),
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
                  : practice
                      ? _question(qs[index])
                      : _examBody(qs),
      bottomNavigationBar: qs == null || qs.isEmpty ? null : _bottomBar(qs),
    ));
  }

  /// The mock exam laid out like the national online exam: on a tablet or a phone turned sideways the question is on
  /// the left and the grid of all question numbers on the right; on a phone held upright a row of question numbers
  /// runs along the top, and the full grid opens from the button at the bottom.
  Widget _examBody(List<EsslceQuestion> qs) => LayoutBuilder(builder: (context, box) {
        void jump(int i) => setState(() => index = i);
        if (box.maxWidth >= 720) {
          return Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Expanded(child: _question(qs[index])),
            Container(
              width: 300,
              decoration: const BoxDecoration(border: Border(left: BorderSide(color: Color(0xFFE4E4E7)))),
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: QuestionGrid(count: qs.length, current: index, answered: picks.keys.toSet(), flagged: flagged, onJump: jump),
              ),
            ),
          ]);
        }
        return Column(children: [
          QuestionStrip(count: qs.length, current: index, answered: picks.keys.toSet(), flagged: flagged, onJump: jump),
          Expanded(child: _question(qs[index])),
        ]);
      });

  Widget _question(EsslceQuestion q) {
    final topic = widget.params['unit'] ?? widget.params['skill'];
    return ListView(
      key: ValueKey(q.id),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
      children: [
        if (topic != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text('Practicing: $topic', style: const TextStyle(color: muted))),
        if (!practice)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Row(children: [
              Expanded(
                child: Text.rich(TextSpan(children: [
                  TextSpan(text: 'Question ${index + 1} ', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                  TextSpan(text: 'of ${questions!.length}', style: const TextStyle(color: muted)),
                ])),
              ),
              OutlinedButton.icon(
                style: flagged.contains(index)
                    ? _rowButton.merge(OutlinedButton.styleFrom(foregroundColor: const Color(0xFFB45309), backgroundColor: const Color(0xFFFFFBEB)))
                    : _rowButton,
                onPressed: () {
                  setState(() => flagged.contains(index) ? flagged.remove(index) : flagged.add(index));
                  _save();
                },
                icon: Icon(flagged.contains(index) ? Icons.flag : Icons.outlined_flag, size: 18),
                label: Text(flagged.contains(index) ? 'Check later' : 'Mark'),
              ),
            ]),
          ),
        Text('${q.paperTitle} · Question ${q.itemNo}', style: const TextStyle(color: muted, fontSize: 14)),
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

  static final _rowButton = OutlinedButton.styleFrom(minimumSize: const Size(0, 48));

  Widget _bottomBar(List<EsslceQuestion> qs) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
          child: practice
              ? FilledButton(
                  onPressed: feedback == null ? null : _next,
                  child: Text(index + 1 < qs.length ? 'Next question' : 'Finish'),
                )
              : Row(children: [
                  // The theme makes buttons full width (Size.fromHeight); inside a Row that is an infinite width and
                  // the layout fails, so these buttons are sized to their text.
                  OutlinedButton.icon(
                      style: _rowButton,
                      onPressed: index == 0 ? null : () => setState(() => index--),
                      icon: const Icon(Icons.chevron_left),
                      label: const Text('Back')),
                  const SizedBox(width: 8),
                  OutlinedButton.icon(
                      style: _rowButton,
                      onPressed: () => _jump(qs), icon: const Icon(Icons.grid_view, size: 18), label: Text('${picks.length} of ${qs.length}')),
                  const Spacer(),
                  if (index + 1 < qs.length)
                    FilledButton.icon(
                        style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
                        onPressed: () => setState(() => index++),
                        icon: const Icon(Icons.chevron_right),
                        label: const Text('Next'),
                        iconAlignment: IconAlignment.end)
                  else
                    FilledButton(
                        style: FilledButton.styleFrom(minimumSize: const Size(0, 48)), onPressed: busy ? null : _submit, child: const Text('Submit exam')),
                ]),
        ),
      );

  void _jump(List<EsslceQuestion> qs) => showModalBottomSheet(
        context: context,
        isScrollControlled: true,
        builder: (c) => SafeArea(
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: MediaQuery.of(c).size.height * 0.8),
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                QuestionGrid(
                  count: qs.length,
                  current: index,
                  answered: picks.keys.toSet(),
                  flagged: flagged,
                  onJump: (i) {
                    setState(() => index = i);
                    Navigator.pop(c);
                  },
                ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: busy
                      ? null
                      : () {
                          Navigator.pop(c);
                          _submit();
                        },
                  child: const Text('Submit exam'),
                ),
              ]),
            ),
          ),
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
    // an unanswered exam question counts as wrong
    final total = [(data?['total'] as int?) ?? 0, results.length].reduce((a, b) => a > b ? a : b);
    final correct = results.where((r) => r.answer.isCorrect).length;
    final pct = total == 0 ? 0 : (100 * correct / total).round();
    final api = _api(context);
    return Scaffold(
      appBar: AppBar(title: Text(prettySubject(subject)), automaticallyImplyLeading: false),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(children: [
              if (data?['timeUp'] == true) const Text("Time's up", style: TextStyle(color: bad, fontWeight: FontWeight.w700)),
              Text('$correct / $total', style: const TextStyle(fontSize: 40, fontWeight: FontWeight.w800, color: brandDark)),
              Text('${mode == 'diagnostic' ? 'Quick check' : mode == 'exam' ? 'Full exam' : 'Practice'} finished · $pct% correct',
                  style: const TextStyle(color: muted, fontSize: 15)),
              if (total > results.length)
                Text('${total - results.length} not answered (counted as wrong)', style: const TextStyle(color: muted, fontSize: 15)),
              const SizedBox(height: 12),
              LinearProgressIndicator(value: pct / 100, minHeight: 8, borderRadius: BorderRadius.circular(8)),
            ]),
          ),
        ),
        if (mode == 'diagnostic')
          const Padding(
            padding: EdgeInsets.only(top: 12),
            child: Text('This was a quick check across topics. Practise each unit to see your real level.',
                style: TextStyle(color: muted, fontSize: 15)),
          ),
        if (mode != 'practice' && correct < total) ...[
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: () => context.go(examPath(kind, subject, '/session?mode=practice&incorrectOnly=1')),
            icon: const Icon(Icons.replay),
            label: const Text('Practise the ones I got wrong'),
          ),
        ],
        const SizedBox(height: 12),
        const PromoButton.premium(why: 'Get Premium to ask about any wrong answer.'),
        if (mode != 'practice') ...[
          const SectionTitle('Your answers (wrong ones first)'),
          for (final r in [...results.where((r) => !r.answer.isCorrect), ...results.where((r) => r.answer.isCorrect)])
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
              Padding(padding: const EdgeInsets.only(top: 8), child: Text(data!.citation!, style: const TextStyle(color: muted, fontSize: 14))),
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

/// The free uses are used up (HTTP 402): the server's message and the Get Premium button. The 402 itself told the
/// session the student is on the free plan (ApiClient.onPaymentRequired), so the button shows.
class PaywallNote extends StatelessWidget {
  const PaywallNote({super.key, this.message});
  final String? message;
  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(message ?? 'You have used all your free uses.', style: const TextStyle(color: ink, fontSize: 15)),
        const SizedBox(height: 8),
        const PromoButton.premium(),
      ]);
}

/// The time left in a full exam. It has its own one-second timer, so only this text is redrawn every second, not
/// the whole question with its pictures. Red in the last 5 minutes, with one warning when they start.
class ExamClock extends StatefulWidget {
  const ExamClock({super.key, required this.endsAt, required this.onTimeUp, required this.onFiveMinutesLeft});
  final DateTime endsAt;
  final VoidCallback onTimeUp, onFiveMinutesLeft;

  @override
  State<ExamClock> createState() => _ExamClockState();
}

class _ExamClockState extends State<ExamClock> {
  Timer? timer;
  late bool warned = _left() <= const Duration(minutes: 5); // no warning when it already started under 5 minutes

  Duration _left() => widget.endsAt.difference(DateTime.now());

  @override
  void initState() {
    super.initState();
    timer = Timer.periodic(const Duration(seconds: 1), (_) => _tick());
    // an exam continued after its time ran out ends straight away
    WidgetsBinding.instance.addPostFrameCallback((_) => _tick());
  }

  void _tick() {
    if (!mounted) return;
    final left = _left();
    if (left <= Duration.zero) {
      timer?.cancel();
      widget.onTimeUp();
      return;
    }
    if (!warned && left <= const Duration(minutes: 5)) {
      warned = true;
      widget.onFiveMinutesLeft();
    }
    setState(() {});
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final d = _left().isNegative ? Duration.zero : _left();
    final text = '${d.inHours > 0 ? '${d.inHours}:' : ''}${(d.inMinutes % 60).toString().padLeft(2, '0')}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';
    return Center(
      child: Padding(
        padding: const EdgeInsets.only(right: 8),
        child: Text(text, style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16, color: d.inMinutes < 5 ? bad : ink)),
      ),
    );
  }
}

/// The grid of every question number in a mock exam: filled when answered, outlined in black where the student is,
/// with a flag on the ones marked to check later. Tapping a number opens that question.
class QuestionGrid extends StatelessWidget {
  const QuestionGrid({super.key, required this.count, required this.current, required this.answered, required this.flagged, required this.onJump});
  final int count, current;
  final Set<int> answered, flagged;
  final void Function(int) onJump;

  @override
  Widget build(BuildContext context) {
    Widget legend(Widget mark, String text) =>
        Row(mainAxisSize: MainAxisSize.min, children: [mark, const SizedBox(width: 6), Text(text, style: const TextStyle(fontSize: 14, color: ink))]);
    Widget box({Color fill = Colors.white, Color border = const Color(0xFFD4D4D8), double width = 1}) => Container(
        width: 16, height: 16, decoration: BoxDecoration(color: fill, border: Border.all(color: border, width: width), borderRadius: BorderRadius.circular(4)));
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('${answered.length} of $count answered', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
      const SizedBox(height: 10),
      Wrap(spacing: 14, runSpacing: 6, children: [
        legend(box(fill: brand, border: brand), 'Answered'),
        legend(box(), 'Not answered'),
        legend(box(border: ink, width: 2), 'You are here'),
        legend(const Icon(Icons.flag, size: 16, color: Color(0xFFF59E0B)), 'Check later'),
      ]),
      const SizedBox(height: 14),
      LayoutBuilder(builder: (context, c) {
        final perRow = (c.maxWidth / 52).floor().clamp(4, 10);
        final size = (c.maxWidth - (perRow - 1) * 8) / perRow;
        return Wrap(spacing: 8, runSpacing: 8, children: [
          for (var i = 0; i < count; i++)
            SizedBox(width: size, height: 48, child: QuestionNumber(i, current: current, answered: answered, flagged: flagged, onJump: onJump)),
        ]);
      }),
    ]);
  }
}

/// A row of question numbers across the top of the exam on a phone held upright; it keeps the current one in view.
class QuestionStrip extends StatefulWidget {
  const QuestionStrip({super.key, required this.count, required this.current, required this.answered, required this.flagged, required this.onJump});
  final int count, current;
  final Set<int> answered, flagged;
  final void Function(int) onJump;

  @override
  State<QuestionStrip> createState() => _QuestionStripState();
}

class _QuestionStripState extends State<QuestionStrip> {
  final scroll = ScrollController();
  static const step = 56.0; // one number box and the gap after it

  @override
  void didUpdateWidget(QuestionStrip old) {
    super.didUpdateWidget(old);
    if (old.current != widget.current && scroll.hasClients) {
      final target = (widget.current * step - (scroll.position.viewportDimension - step) / 2).clamp(0.0, scroll.position.maxScrollExtent);
      scroll.animateTo(target, duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
    }
  }

  @override
  void dispose() {
    scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Container(
        height: 64,
        decoration: const BoxDecoration(color: Colors.white, border: Border(bottom: BorderSide(color: Color(0xFFE4E4E7)))),
        child: ListView.builder(
          controller: scroll,
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          itemCount: widget.count,
          itemBuilder: (_, i) => Padding(
            padding: const EdgeInsets.only(right: 8),
            child: SizedBox(
                width: 48,
                child: QuestionNumber(i, current: widget.current, answered: widget.answered, flagged: widget.flagged, onJump: widget.onJump)),
          ),
        ),
      );
}

class QuestionNumber extends StatelessWidget {
  const QuestionNumber(this.i, {super.key, required this.current, required this.answered, required this.flagged, required this.onJump});
  final int i, current;
  final Set<int> answered, flagged;
  final void Function(int) onJump;

  @override
  Widget build(BuildContext context) {
    final done = answered.contains(i);
    return Stack(clipBehavior: Clip.none, children: [
      Positioned.fill(
        child: Material(
          color: done ? brand : Colors.white,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(8),
            side: BorderSide(color: i == current ? ink : (done ? brand : const Color(0xFFD4D4D8)), width: i == current ? 2.5 : 1),
          ),
          child: InkWell(
            borderRadius: BorderRadius.circular(8),
            onTap: () => onJump(i),
            child: Center(
                child: Text('${i + 1}', style: TextStyle(color: done ? Colors.white : ink, fontWeight: FontWeight.w700, fontSize: 15))),
          ),
        ),
      ),
      if (flagged.contains(i)) const Positioned(top: -6, right: -4, child: Icon(Icons.flag, size: 16, color: Color(0xFFF59E0B))),
    ]);
  }
}
