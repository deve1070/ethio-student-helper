// Home (frontend/src/pages/Dashboard.tsx), Ask (explain/ExplainPage.tsx), study notes (notes/*) and the weekly study
// plan (studyplan/StudyPlanPage.tsx).
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../api/esh_api.dart';
import '../../api/models.dart';
import '../../state/session.dart';
import '../../ui/math_text.dart';
import '../../ui/promo_buttons.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import '../esslce/esslce_screens.dart' show PaywallNote;
import '../practice/practice_screens.dart' show ReadinessCard;

EshApi _api(BuildContext c) => c.read<Session>().api;
String _enc(String s) => Uri.encodeComponent(s);
String _todayIso() => DateTime.now().toIso8601String().substring(0, 10);

/// Where a study-plan task opens (frontend/src/lib/studyPlanTasks.ts taskHref).
String taskRoute(StudyPlanTask t) {
  final s = t.subject;
  if (t.kind == 'ask') return '/explain';
  if (t.kind == 'notes' && s != null) return t.unit != null ? '/notes/${_enc(s)}/${_enc(t.unit!)}' : '/notes/${_enc(s)}';
  if (t.kind == 'practice' && s != null) return t.unit != null ? '/practice/${_enc(s)}/session?units=${_enc(t.unit!)}' : '/practice/${_enc(s)}';
  if (t.kind == 'esslce' && s != null) {
    // the plan prepares for the national exam, so it opens the ESSLCE section
    final skill = t.j['skill'] as String?;
    if (t.unit != null) return examPath('national', s, '/session?mode=practice&unit=${_enc(t.unit!)}');
    if (skill != null) return examPath('national', s, '/session?mode=practice&skill=${_enc(skill)}');
    return examPath('national', s);
  }
  return '/';
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final EshApi api = _api(context);
  StudyPlan? week;
  bool weekLoaded = false;
  int streak = 0;
  List<Json> review = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final session = context.read<Session>();
    if (session.offline) session.refreshProfile().catchError((_) {});
    if (session.premium == null) session.refreshPremium();
    api.progress.streak().then((s) => mounted ? setState(() => streak = s) : null).catchError((_) => null);
    api.esslce
        .reviewCount()
        .then((r) => mounted ? setState(() => review = (r['subjects'] as List? ?? const []).cast<Json>()) : null)
        .catchError((_) => null);
    try {
      final w = await api.studyPlan.week();
      if (mounted) setState(() => week = w);
    } catch (_) {
      // the rest of home works without the plan
    } finally {
      if (mounted) setState(() => weekLoaded = true);
    }
  }

  Future<void> _toggle(int day, int task, bool done) async {
    try {
      final w = await api.studyPlan.markDone(day, task, done);
      setState(() => week = w);
    } catch (e) {
      if (mounted) showSnack(context, errorMessage(e));
    }
  }

  /// The one big button under the greeting: questions due for review first, otherwise the practice that fits the
  /// student's grade, on their first chosen subject.
  Widget _mainAction(BuildContext context, Profile? p) {
    final due = review.where((r) => (r['due'] as num? ?? 0) > 0).toList();
    final subject = p?.subjectsSelected.firstOrNull;
    final grade = p?.gradeLevel ?? 12;
    final (String label, IconData icon, VoidCallback go) = due.isNotEmpty
        ? (
            'Review ${due.fold<num>(0, (n, r) => n + (r['due'] as num))} questions now',
            Icons.event_repeat,
            () => context.push(examPath(due.first['kind'] as String, due.first['subject'] as String, '/session?mode=practice&review=1')),
          )
        : grade >= 12
            ? (
                'Practise past exam questions',
                Icons.school,
                () => subject == null ? context.go('/exams') : context.push(examPath('national', subject)),
              )
            : (
                'Practise textbook questions',
                Icons.fact_check,
                () => subject == null ? context.go('/practice') : context.push('/practice/${_enc(subject)}'),
              );
    return FilledButton.icon(
      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(56), textStyle: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
      onPressed: go,
      icon: Icon(icon),
      label: Text(label),
    );
  }

  @override
  Widget build(BuildContext context) {
    final session = context.watch<Session>();
    final p = session.profile;
    final dayIndex = week?.days.indexWhere((d) => d.date == _todayIso()) ?? -1;
    final today = dayIndex >= 0 ? week!.days[dayIndex] : null;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(padding: const EdgeInsets.all(16), children: [
            if (session.offline)
              Container(
                margin: const EdgeInsets.only(bottom: 12),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(color: const Color(0xFFFFFBEB), borderRadius: BorderRadius.circular(12)),
                child: const Row(children: [
                  Icon(Icons.cloud_off, color: Color(0xFFB45309)),
                  SizedBox(width: 10),
                  Expanded(child: Text('You are offline. Some things will not load until you reconnect.', style: TextStyle(fontSize: 15))),
                ]),
              ),
            Row(children: [
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Hi, ${p?.displayName.split(' ').first ?? 'there'}',
                      style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
                  Text('Grade ${p?.gradeLevel ?? 12}', style: const TextStyle(color: muted, fontSize: 15)),
                ]),
              ),
              if (streak > 0)
                Chip(avatar: const Icon(Icons.local_fire_department, color: accent), label: Text('$streak-day streak')),
            ]),
            const SizedBox(height: 16),
            _mainAction(context, p),
            const SizedBox(height: 12),
            const PromoButton.premium(why: 'Get Premium: unlimited answers and explanations for a full year.'),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    const Expanded(child: Text("Today's plan", style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16))),
                    if (week != null) TextButton(onPressed: () => context.push('/study-plan'), child: const Text('Full week')),
                  ]),
                  if (!weekLoaded) const LinearProgressIndicator(),
                  if (weekLoaded && today == null) ...[
                    const Text('Set your exam date and subjects in your profile to get a weekly plan.', style: TextStyle(color: muted, fontSize: 15)),
                    Align(
                      alignment: Alignment.centerLeft,
                      child: TextButton(onPressed: () => context.go('/profile'), child: const Text('Set it now')),
                    ),
                  ],
                  if (today != null) ...[
                    if (today.rationale.isNotEmpty) Text(today.rationale, style: const TextStyle(color: muted, fontSize: 15)),
                    if (today.tasks.isNotEmpty)
                      const Padding(
                        padding: EdgeInsets.only(top: 4),
                        child: Text('Tap a task to start it. Tick the box when you finish.', style: TextStyle(color: muted, fontSize: 14)),
                      ),
                    for (var i = 0; i < today.tasks.length; i++)
                      TaskRow(task: today.tasks[i], onToggle: (v) => _toggle(dayIndex, i, v)),
                  ],
                ]),
              ),
            ),
            const SizedBox(height: 12),
            if (p?.telegramLinked == false)
              const PromoButton.connectBot(why: 'Get daily questions on Telegram.')
            else if (p?.privateGroupUrl != null)
              const PromoButton.telegramGroup(why: 'Daily challenge on Telegram, every evening.')
            else
              const PromoButton.telegramGroup(why: 'Study tips and daily questions on our Telegram channel.'),
            const SizedBox(height: 16),
            GridView.count(
              crossAxisCount: 2,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              mainAxisSpacing: 12,
              crossAxisSpacing: 12,
              childAspectRatio: 1.1,
              children: [
                _Tile(Icons.quiz_outlined, 'Ask a question', 'Get an answer from your textbook', brand, '/explain'),
                _Tile(Icons.menu_book_outlined, 'Study notes', 'Summaries and formulas', const Color(0xFF059669), '/notes'),
                _Tile(Icons.calendar_month_outlined, 'Study plan', 'Your week at a glance', accent, '/study-plan'),
                _Tile(Icons.bar_chart, 'My progress', 'See what to study next', ink, '/progress', tab: true),
                _Tile(Icons.error_outline, 'My mistakes', 'Learn from wrong answers', bad, '/mistakes'),
                session.premium == true
                    ? _Tile(Icons.workspace_premium, 'Premium', 'Your plan and invites', const Color(0xFF7C3AED), '/subscription')
                    : _Tile(Icons.workspace_premium_outlined, 'Get Premium', 'Unlimited explanations', const Color(0xFF7C3AED), '/subscription'),
              ],
            ),
            const SizedBox(height: 16),
            const ReadinessCard(),
          ]),
        ),
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile(this.icon, this.title, this.hint, this.color, this.to, {this.tab = false});
  final IconData icon;
  final String title, hint, to;
  final Color color;
  final bool tab; // the page is a bottom tab: switch to that tab instead of opening a second copy above Home
  @override
  Widget build(BuildContext context) => TapCard(
        onTap: () => tab ? context.go(to) : context.push(to),
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(10)),
            child: Icon(icon, color: Colors.white, size: 22),
          ),
          Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16), maxLines: 1, overflow: TextOverflow.ellipsis),
            Text(hint, style: const TextStyle(color: muted, fontSize: 14), maxLines: 2, overflow: TextOverflow.ellipsis),
          ]),
        ]),
      );
}

class TaskRow extends StatelessWidget {
  const TaskRow({super.key, required this.task, required this.onToggle});
  final StudyPlanTask task;
  final ValueChanged<bool> onToggle;
  @override
  Widget build(BuildContext context) => Row(children: [
        Checkbox(value: task.done, onChanged: (v) => onToggle(v ?? false)),
        Expanded(
          child: InkWell(
            onTap: () => context.push(taskRoute(task)),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Text(
                '${task.label}${task.minutes != null ? ' · ${task.minutes} min' : ''}',
                style: TextStyle(decoration: task.done ? TextDecoration.lineThrough : null, color: task.done ? muted : ink),
              ),
            ),
          ),
        ),
        const Icon(Icons.chevron_right, color: muted, size: 18),
      ]);
}

class StudyPlanScreen extends StatefulWidget {
  const StudyPlanScreen({super.key});
  @override
  State<StudyPlanScreen> createState() => _StudyPlanScreenState();
}

class _StudyPlanScreenState extends State<StudyPlanScreen> {
  StudyPlan? updated;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Study plan')),
        body: Loader<StudyPlan>(
          load: () => _api(context).studyPlan.week(),
          builder: (context, loaded, _) {
            final w = updated ?? loaded;
            return ListView(padding: const EdgeInsets.all(16), children: [
              const PromoButton.connectBot(why: 'Get a daily reminder on Telegram.'),
              const SizedBox(height: 8),
              if (w.daysRemaining != null) Text('${w.daysRemaining} days until your exam', style: const TextStyle(fontWeight: FontWeight.w700)),
              if (w.weeklyNote.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: MathText(w.weeklyNote, style: const TextStyle(color: muted))),
              if (!w.realistic)
                Container(
                  margin: const EdgeInsets.only(top: 10),
                  padding: const EdgeInsets.fromLTRB(12, 10, 4, 4),
                  decoration: BoxDecoration(color: const Color(0xFFFFFBEB), borderRadius: BorderRadius.circular(12)),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('To finish everything before the exam, study about ${w.shortfallMinutes} more minutes a day.',
                        style: const TextStyle(color: Color(0xFF92400E), fontSize: 15)),
                    TextButton(onPressed: () => context.go('/profile'), child: const Text('Change daily goal')),
                  ]),
                ),
              for (var d = 0; d < w.days.length; d++)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(_dayLabel(context, w.days[d].date), style: const TextStyle(fontWeight: FontWeight.w700)),
                        if (w.days[d].rationale.isNotEmpty) Text(w.days[d].rationale, style: const TextStyle(color: muted, fontSize: 14)),
                        for (var t = 0; t < w.days[d].tasks.length; t++)
                          TaskRow(
                            task: w.days[d].tasks[t],
                            onToggle: (v) async {
                              try {
                                final next = await _api(context).studyPlan.markDone(d, t, v);
                                setState(() => updated = next);
                              } catch (e) {
                                if (context.mounted) showSnack(context, errorMessage(e));
                              }
                            },
                          ),
                      ]),
                    ),
                  ),
                ),
            ]);
          },
        ),
      );

  String _dayLabel(BuildContext context, String iso) {
    final d = DateTime.tryParse(iso);
    if (d == null) return iso;
    if (iso == _todayIso()) return 'Today';
    return MaterialLocalizations.of(context).formatFullDate(d);
  }
}

class ExplainScreen extends StatefulWidget {
  const ExplainScreen({super.key});
  @override
  State<ExplainScreen> createState() => _ExplainScreenState();
}

class _ExplainScreenState extends State<ExplainScreen> {
  late final EshApi api = _api(context);
  late int grade = context.read<Session>().grade;
  List<String> subjects = [];
  String? subject;
  final question = TextEditingController();
  bool loading = false;
  String? stage, error;
  bool paywall = false;
  ExplainResponse? result;
  Entitlement? plan; // free students see how many free uses are left

  @override
  void initState() {
    super.initState();
    _subjects();
    _plan();
  }

  Future<void> _plan() async {
    try {
      final e = await api.payments.entitlement();
      if (mounted) setState(() => plan = e);
    } catch (_) {}
  }

  Future<void> _subjects() async {
    final chosen = context.read<Session>().profile?.subjectsSelected ?? const <String>[];
    try {
      final s = await api.practice.subjects(grade);
      final names = s.map((x) => x.subject).toList();
      // start on the student's first chosen subject, so most questions need no picking
      final mine = chosen.where(names.contains).firstOrNull;
      setState(() => (subjects = names, subject = mine));
    } catch (_) {
      setState(() => subjects = []);
    }
  }

  Future<void> _ask() async {
    if (subject == null || question.text.trim().length < 3) return setState(() => error = 'Pick a subject and type your question.');
    FocusScope.of(context).unfocus();
    setState(() => (loading = true, error = null, paywall = false, result = null, stage = null));
    try {
      final r = await api.explain(grade, subject!, question.text.trim(), (s) => mounted ? setState(() => stage = s) : null);
      setState(() => result = r);
      if (plan != null && !plan!.active) _plan();
    } catch (e) {
      setState(() => (error = errorMessage(e), paywall = e is ApiError && e.status == 402));
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Ask a question')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          const Text('Answers come from your Ethiopian textbooks, with the page to read.', style: TextStyle(color: muted, fontSize: 15)),
          const SizedBox(height: 14),
          Row(children: [
            SizedBox(
              width: 110,
              child: DropdownButtonFormField<int>(
                initialValue: grade,
                decoration: const InputDecoration(labelText: 'Grade'),
                items: [for (final g in [9, 10, 11, 12]) DropdownMenuItem(value: g, child: Text('$g'))],
                onChanged: (g) {
                  setState(() => grade = g ?? grade);
                  _subjects();
                },
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: DropdownButtonFormField<String>(
                key: ValueKey('subj$grade${subjects.length}'),
                initialValue: subject,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Subject'),
                items: [for (final s in subjects) DropdownMenuItem(value: s, child: Text(prettySubject(s)))],
                onChanged: (s) => setState(() => subject = s),
              ),
            ),
          ]),
          const SizedBox(height: 12),
          TextField(
            controller: question,
            minLines: 3,
            maxLines: 8,
            decoration: const InputDecoration(hintText: 'Type your question, e.g. What is photosynthesis?'),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(onPressed: loading ? null : _ask, icon: const Icon(Icons.search), label: Text(loading ? 'Finding the answer…' : 'Get answer')),
          if (plan != null && !plan!.active && !paywall) ...[
            const SizedBox(height: 8),
            Text(
                plan!.quota - plan!.used > 0
                    ? 'You have ${plan!.quota - plan!.used} free use${plan!.quota - plan!.used == 1 ? '' : 's'} left.'
                    : 'You have used all your free uses.',
                textAlign: TextAlign.center,
                style: const TextStyle(color: muted, fontSize: 15)),
            const SizedBox(height: 8),
            const PromoButton.premium(),
          ],
          if (loading) ...[
            const SizedBox(height: 14),
            const LinearProgressIndicator(),
            if (stage != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text(stage!, style: const TextStyle(color: muted))),
          ],
          if (paywall) ...[const SizedBox(height: 14), PaywallNote(message: error)],
          if (error != null && !paywall) Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, style: const TextStyle(color: bad))),
          if (result != null) ...[
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  MathText(result!.answer),
                  if (result!.citations.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    const Text('Read more in', style: TextStyle(fontWeight: FontWeight.w700)),
                    for (final c in result!.citations)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Row(children: [
                          const Icon(Icons.menu_book, size: 15, color: muted),
                          const SizedBox(width: 6),
                          Expanded(child: Text(c.label, style: const TextStyle(color: muted, fontSize: 14))),
                        ]),
                      ),
                  ],
                ]),
              ),
            ),
          ],
        ]),
      );
}

class NotesSubjectsScreen extends StatelessWidget {
  const NotesSubjectsScreen({super.key});
  @override
  Widget build(BuildContext context) {
    final grade = context.read<Session>().grade;
    return Scaffold(
      appBar: AppBar(title: Text('Grade $grade notes')),
      body: Loader<List<String>>(
        load: () => _api(context).notes.subjects(grade),
        builder: (context, subjects, _) => subjects.isEmpty
            ? const EmptyState('No notes for this grade yet', icon: Icons.menu_book_outlined)
            : ListView(padding: const EdgeInsets.all(16), children: [
                for (final s in subjects) ListTileCard(title: prettySubject(s), onTap: () => context.push('/notes/${_enc(s)}')),
              ]),
      ),
    );
  }
}

class NotesUnitsScreen extends StatelessWidget {
  const NotesUnitsScreen({super.key, required this.subject});
  final String subject;
  @override
  Widget build(BuildContext context) {
    final grade = context.read<Session>().grade;
    return Scaffold(
      appBar: AppBar(title: Text(prettySubject(subject))),
      body: Loader<List<String>>(
        load: () => _api(context).notes.units(grade, subject),
        builder: (context, units, _) => units.isEmpty
            ? const EmptyState('No notes for this subject yet', icon: Icons.menu_book_outlined)
            : ListView(padding: const EdgeInsets.all(16), children: [
                for (final u in units) ListTileCard(title: u, onTap: () => context.push('/notes/${_enc(subject)}/${_enc(u)}')),
              ]),
      ),
    );
  }
}

class NoteDetailScreen extends StatefulWidget {
  const NoteDetailScreen({super.key, required this.subject, required this.unit});
  final String subject, unit;
  @override
  State<NoteDetailScreen> createState() => _NoteDetailScreenState();
}

class _NoteDetailScreenState extends State<NoteDetailScreen> {
  StudyNote? note;
  String? stage, error;
  bool paywall = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => (error = null, paywall = false));
    try {
      final n = await _api(context).notes.note(
          context.read<Session>().grade, widget.subject, widget.unit, (s) => mounted ? setState(() => stage = s) : null);
      setState(() => note = n);
    } catch (e) {
      setState(() => (error = errorMessage(e), paywall = e is ApiError && e.status == 402));
    }
  }

  @override
  Widget build(BuildContext context) {
    final n = note;
    return Scaffold(
      appBar: AppBar(title: Text(widget.unit, maxLines: 1, overflow: TextOverflow.ellipsis)),
      body: paywall
          ? Padding(padding: const EdgeInsets.all(16), child: PaywallNote(message: error))
          : error != null
              ? ErrorState(error!, onRetry: _load)
              : n == null
                  ? Center(
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                        const CircularProgressIndicator(),
                        const SizedBox(height: 12),
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 24),
                          child: Text(stage ?? 'Preparing your notes. The first time can take up to a minute.',
                              textAlign: TextAlign.center, style: const TextStyle(color: muted, fontSize: 15)),
                        ),
                      ]),
                    )
                  : ListView(padding: const EdgeInsets.all(16), children: [
                      if (n.overview.isNotEmpty) Card(child: Padding(padding: const EdgeInsets.all(14), child: MathText(n.overview))),
                      for (final s in n.sections)
                        Padding(
                          padding: const EdgeInsets.only(top: 14),
                          child: Card(
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                MathText('${s.number} ${s.heading}'.trim(), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                                const SizedBox(height: 6),
                                MathText(s.summary),
                                for (final ex in s.examples)
                                  Container(
                                    margin: const EdgeInsets.only(top: 8),
                                    padding: const EdgeInsets.all(10),
                                    decoration: BoxDecoration(color: brandSoft, borderRadius: BorderRadius.circular(10)),
                                    child: MathText(ex),
                                  ),
                                if (s.citation != null)
                                  Padding(padding: const EdgeInsets.only(top: 8), child: Text(s.citation!, style: const TextStyle(color: muted, fontSize: 14))),
                              ]),
                            ),
                          ),
                        ),
                    ]),
    );
  }
}
