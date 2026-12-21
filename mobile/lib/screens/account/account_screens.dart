// Leaderboard, subscription and receipt payment, referrals, profile settings and account deletion
// (frontend/src/pages/leaderboard, payments, Profile.tsx, account/DeleteAccountPage.tsx).
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../api/client.dart';
import '../../api/esh_api.dart';
import '../../api/models.dart';
import '../../state/session.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';

EshApi _api(BuildContext c) => c.read<Session>().api;

class LeaderboardScreen extends StatelessWidget {
  const LeaderboardScreen({super.key});

  Widget _board(BuildContext context, Future<List<LeaderRow>> Function() load, String Function(LeaderRow) score) =>
      Loader<List<LeaderRow>>(
        load: load,
        builder: (context, rows, reload) => rows.isEmpty
            ? const EmptyState('No one on the board yet', icon: Icons.emoji_events_outlined, subtitle: 'Join the daily challenge in our Telegram group.')
            : RefreshIndicator(
                onRefresh: () async => reload(),
                child: ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: rows.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (context, i) => Card(
                    child: ListTile(
                      leading: CircleAvatar(
                        backgroundColor: i < 3 ? accent : brandSoft,
                        child: Text('${i + 1}', style: TextStyle(color: i < 3 ? Colors.white : brandDark, fontWeight: FontWeight.w700)),
                      ),
                      title: Text(rows[i].name),
                      trailing: Text(score(rows[i]), style: const TextStyle(fontWeight: FontWeight.w700)),
                    ),
                  ),
                ),
              ),
      );

  @override
  Widget build(BuildContext context) => DefaultTabController(
        length: 2,
        child: Scaffold(
          appBar: AppBar(
            title: const Text('Leaderboard'),
            bottom: const TabBar(tabs: [Tab(text: 'This week'), Tab(text: 'Most consistent')]),
          ),
          body: TabBarView(children: [
            _board(context, () => _api(context).leaderboard.weekly(), (r) => '${r.correct}/${r.answered}'),
            _board(context, () => _api(context).leaderboard.consistency(), (r) => '${r.days} days'),
          ]),
        ),
      );
}

class SubscriptionScreen extends StatelessWidget {
  const SubscriptionScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Subscription')),
        body: Loader<(Entitlement, ReferralSummary?)>(
          load: () async {
            final api = _api(context);
            final ent = await api.payments.entitlement();
            final refs = await api.payments.referrals().then<ReferralSummary?>((r) => r).catchError((_) => null);
            return (ent, refs);
          },
          builder: (context, data, reload) {
            final (e, refs) = data;
            final profile = context.read<Session>().profile;
            final code = profile?.referralCode ?? '';
            final link = profile?.inviteLink ?? '';
            return ListView(padding: const EdgeInsets.all(16), children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Row(children: [
                      Icon(e.active ? Icons.verified : Icons.lock_open, color: e.active ? good : muted),
                      const SizedBox(width: 8),
                      Text(e.active ? 'Subscribed' : 'Free plan', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                    ]),
                    const SizedBox(height: 8),
                    if (e.active && e.expiresAt != null)
                      Text('Active until ${e.expiresAt!.substring(0, 10)}', style: const TextStyle(color: muted)),
                    if (!e.active) ...[
                      Text('${e.used} of ${e.quota} free AI explanations used.', style: const TextStyle(color: muted)),
                      const SizedBox(height: 12),
                      FilledButton(onPressed: () => context.push('/subscribe'), child: const Text('Subscribe for a year')),
                    ],
                  ]),
                ),
              ),
              if (refs != null) ...[
                const SectionTitle('INVITE FRIENDS'),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Earn ${refs.rewardPerReferral} ETB for every friend who signs up with your invite link '
                          'or code and subscribes.'),
                      const SizedBox(height: 10),
                      if (link.isNotEmpty) ...[
                        Row(children: [
                          const Icon(Icons.link, color: brandDark),
                          const SizedBox(width: 8),
                          Expanded(child: Text(link, maxLines: 1, overflow: TextOverflow.ellipsis)),
                          IconButton(
                            tooltip: 'Copy invite link',
                            icon: const Icon(Icons.copy),
                            onPressed: () {
                              Clipboard.setData(ClipboardData(text: link));
                              showSnack(context, 'Invite link copied');
                            },
                          ),
                        ]),
                        FilledButton.icon(
                          icon: const Icon(Icons.share),
                          label: const Text('Share invite link'),
                          onPressed: () => SharePlus.instance.share(
                              ShareParams(text: 'Join me on Ethiopian Student Helper to practise past ESSLCE exams: $link')),
                        ),
                        const SizedBox(height: 10),
                        const Text('Or share your code', style: TextStyle(color: muted)),
                      ],
                      Row(children: [
                        Expanded(child: Text(code, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: 2))),
                        IconButton(
                          icon: const Icon(Icons.copy),
                          onPressed: () {
                            Clipboard.setData(ClipboardData(text: code));
                            showSnack(context, 'Code copied');
                          },
                        ),
                      ]),
                      const Divider(),
                      Text('${refs.paidReferrals} friends subscribed · ${refs.earned} ETB earned · ${refs.available} ETB available'),
                      if (refs.available > 0) ...[
                        const SizedBox(height: 10),
                        OutlinedButton(onPressed: () => _payout(context, reload), child: const Text('Request payout')),
                      ],
                      for (final r in refs.requests)
                        Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Text('${r['amount_etb']} ETB · ${r['method']} · ${r['status']}', style: const TextStyle(color: muted)),
                        ),
                    ]),
                  ),
                ),
              ],
            ]);
          },
        ),
      );

  Future<void> _payout(BuildContext context, VoidCallback reload) async {
    final account = TextEditingController(), name = TextEditingController();
    var method = 'telebirr';
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Request payout'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            SegmentedButton<String>(
              segments: const [ButtonSegment(value: 'telebirr', label: Text('Telebirr')), ButtonSegment(value: 'cbe', label: Text('CBE'))],
              selected: {method},
              onSelectionChanged: (s) => set(() => method = s.first),
            ),
            const SizedBox(height: 10),
            TextField(controller: account, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Account or phone number')),
            const SizedBox(height: 10),
            TextField(controller: name, decoration: const InputDecoration(labelText: 'Account holder name')),
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Request')),
          ],
        ),
      ),
    );
    if (ok != true || !context.mounted) return;
    try {
      await _api(context).payments.requestPayout(method, account.text.trim(), name.text.trim());
      reload();
    } catch (e) {
      if (context.mounted) showSnack(context, errorMessage(e));
    }
  }
}

class BuyScreen extends StatefulWidget {
  const BuyScreen({super.key});
  @override
  State<BuyScreen> createState() => _BuyScreenState();
}

class _BuyScreenState extends State<BuyScreen> {
  final tx = TextEditingController();
  XFile? receipt;
  bool busy = false;
  String? error;
  Json? result;

  Future<void> _pick(ImageSource source) async {
    final f = await ImagePicker().pickImage(source: source, maxWidth: 2000, imageQuality: 85);
    if (f != null) setState(() => receipt = f);
  }

  Future<void> _submit() async {
    if (tx.text.trim().isEmpty || receipt == null) return setState(() => error = 'Enter the transaction ID and add the receipt photo.');
    setState(() => (busy = true, error = null));
    try {
      final r = await _api(context).payments.submitReceipt(tx.text.trim(), await receipt!.readAsBytes(), receipt!.name);
      setState(() => result = r);
      if (r['status'] == 'completed' && mounted) await context.read<Session>().refreshProfile();
    } catch (e) {
      setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Subscribe')),
        body: result != null
            ? Padding(
                padding: const EdgeInsets.all(24),
                child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Icon(result!['status'] == 'completed' ? Icons.check_circle : Icons.schedule,
                      size: 56, color: result!['status'] == 'completed' ? good : accent),
                  const SizedBox(height: 12),
                  Text('${result!['message'] ?? ''}', textAlign: TextAlign.center, style: const TextStyle(fontSize: 16)),
                  const SizedBox(height: 20),
                  FilledButton(onPressed: () => context.pop(), child: const Text('Done')),
                ]),
              )
            : Loader<PublicConfig>(
                load: () => _api(context).auth.publicConfig(),
                builder: (context, c, _) => ListView(padding: const EdgeInsets.all(16), children: [
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('Send ${c.subscriptionPriceEtb} ETB to one of these, then submit your receipt below. '
                            "That's a full year of unlimited access, one payment."),
                        const SizedBox(height: 10),
                        SelectableText('Telebirr: ${c.telebirrNumber}', style: const TextStyle(fontWeight: FontWeight.w700)),
                        SelectableText('CBE: ${c.cbeAccount}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      ]),
                    ),
                  ),
                  const SizedBox(height: 16),
                  TextField(controller: tx, decoration: const InputDecoration(labelText: 'Transaction ID from your receipt')),
                  const SizedBox(height: 12),
                  if (receipt != null)
                    ListTile(
                      leading: const Icon(Icons.image, color: brand),
                      title: Text(receipt!.name, maxLines: 1, overflow: TextOverflow.ellipsis),
                      trailing: IconButton(icon: const Icon(Icons.close), onPressed: () => setState(() => receipt = null)),
                    )
                  else
                    Row(children: [
                      Expanded(child: OutlinedButton.icon(onPressed: () => _pick(ImageSource.gallery), icon: const Icon(Icons.photo), label: const Text('Gallery'))),
                      const SizedBox(width: 10),
                      Expanded(child: OutlinedButton.icon(onPressed: () => _pick(ImageSource.camera), icon: const Icon(Icons.photo_camera), label: const Text('Camera'))),
                    ]),
                  if (error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, style: const TextStyle(color: bad))),
                  const SizedBox(height: 16),
                  FilledButton(onPressed: busy ? null : _submit, child: Text(busy ? 'Checking your receipt…' : 'Submit receipt')),
                ]),
              ),
      );
}

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  Future<void> _update(BuildContext context, Json body) async {
    final session = context.read<Session>();
    try {
      session.setProfile(await session.api.auth.updateMe(body));
    } catch (e) {
      if (context.mounted) showSnack(context, errorMessage(e));
    }
  }

  Future<void> _open(String? url) async {
    if (url != null) await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final session = context.watch<Session>();
    final p = session.profile;
    if (p == null) return const SizedBox.shrink();
    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Row(children: [
          CircleAvatar(radius: 28, backgroundColor: brand, child: Text(p.displayName[0].toUpperCase(), style: const TextStyle(color: Colors.white, fontSize: 22))),
          const SizedBox(width: 14),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(p.displayName, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              Text(p.phoneNumber ?? p.email ?? '', style: const TextStyle(color: muted)),
            ]),
          ),
        ]),
        const SectionTitle('STUDY SETTINGS'),
        Card(
          child: Column(children: [
            ListTile(
              title: const Text('Grade'),
              trailing: DropdownButton<int>(
                value: p.gradeLevel,
                underline: const SizedBox.shrink(),
                items: [for (final g in [9, 10, 11, 12]) DropdownMenuItem(value: g, child: Text('Grade $g'))],
                onChanged: (g) => g == null ? null : _update(context, {'grade_level': g}),
              ),
            ),
            if ((p.gradeLevel ?? 12) >= 11)
              ListTile(
                title: const Text('Stream'),
                trailing: DropdownButton<String>(
                  value: p.stream,
                  underline: const SizedBox.shrink(),
                  items: const [
                    DropdownMenuItem(value: 'natural_science', child: Text('Natural Science')),
                    DropdownMenuItem(value: 'social_science', child: Text('Social Science')),
                  ],
                  onChanged: (s) => s == null ? null : _update(context, {'stream': s}),
                ),
              ),
            ListTile(
              title: const Text('Exam date'),
              subtitle: Text(p.examDate ?? 'Not set'),
              trailing: const Icon(Icons.edit_calendar),
              onTap: () async {
                final now = DateTime.now();
                final d = await showDatePicker(
                    context: context, firstDate: now, lastDate: DateTime(now.year + 2), initialDate: DateTime.tryParse(p.examDate ?? '') ?? now);
                if (d != null && context.mounted) await _update(context, {'exam_date': d.toIso8601String().substring(0, 10)});
              },
            ),
            ListTile(
              title: const Text('Daily goal'),
              trailing: DropdownButton<int>(
                value: [15, 30, 45, 60, 90].contains(p.dailyGoalMinutes) ? p.dailyGoalMinutes : null,
                hint: Text('${p.dailyGoalMinutes ?? 30} min'),
                underline: const SizedBox.shrink(),
                items: [for (final m in [15, 30, 45, 60, 90]) DropdownMenuItem(value: m, child: Text('$m min'))],
                onChanged: (m) => m == null ? null : _update(context, {'daily_goal_minutes': m}),
              ),
            ),
            ListTile(
              title: const Text('School'),
              subtitle: Text(p.schoolName ?? 'Not set'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => _pickSchool(context),
            ),
            SwitchListTile(
              title: const Text('Study tips from the Telegram bot'),
              value: !p.nudgesOff,
              onChanged: (on) async {
                try {
                  await session.api.auth.setTips(!on);
                  await session.refreshProfile();
                } catch (e) {
                  if (context.mounted) showSnack(context, errorMessage(e));
                }
              },
            ),
          ]),
        ),
        const SectionTitle('MORE'),
        Card(
          child: Column(children: [
            ListTile(leading: const Icon(Icons.workspace_premium_outlined), title: const Text('Subscription and referrals'), onTap: () => context.push('/subscription')),
            ListTile(leading: const Icon(Icons.edit_note), title: const Text('Change subjects'), onTap: () => _pickSubjects(context)),
            if (p.telegramChannelUrl != null)
              ListTile(leading: const Icon(Icons.campaign_outlined), title: const Text('Our Telegram channel'), onTap: () => _open(p.telegramChannelUrl)),
            if (p.telegramBotUrl != null)
              ListTile(
                leading: const Icon(Icons.smart_toy_outlined),
                title: Text(p.telegramLinked ? 'Telegram bot (linked)' : 'Link the Telegram bot'),
                onTap: () => _open(p.telegramBotUrl),
              ),
            if (p.privateGroupUrl != null)
              ListTile(leading: const Icon(Icons.groups_outlined), title: const Text('Daily challenge group'), onTap: () => _open(p.privateGroupUrl)),
          ]),
        ),
        const SizedBox(height: 16),
        OutlinedButton.icon(onPressed: () => session.signOut(), icon: const Icon(Icons.logout), label: const Text('Log out')),
        TextButton(
          onPressed: () => launchUrl(Uri.parse('$webBaseUrl/privacy'), mode: LaunchMode.externalApplication),
          child: const Text('Privacy policy'),
        ),
        TextButton(
          onPressed: () => context.push('/delete-account'),
          child: const Text('Delete my account', style: TextStyle(color: bad)),
        ),
      ]),
    );
  }

  Future<void> _pickSchool(BuildContext context) async {
    final schools = await _api(context).auth.schools().catchError((_) => <School>[]);
    if (!context.mounted) return;
    final picked = await showModalBottomSheet<int?>(
      context: context,
      isScrollControlled: true,
      builder: (c) => DraggableScrollableSheet(
        expand: false,
        builder: (c, scroll) => ListView(controller: scroll, children: [
          const ListTile(title: Text('Your school', style: TextStyle(fontWeight: FontWeight.w700))),
          ListTile(title: const Text('No school'), onTap: () => Navigator.pop(c, -1)),
          for (final s in schools) ListTile(title: Text(s.name), onTap: () => Navigator.pop(c, s.id)),
        ]),
      ),
    );
    if (picked != null && context.mounted) await _update(context, {'school_id': picked == -1 ? null : picked});
  }

  Future<void> _pickSubjects(BuildContext context) async {
    final session = context.read<Session>();
    final streams = await session.api.auth.streams().catchError((_) => StreamSubjects([], [], []));
    if (!context.mounted) return;
    final all = streams.forStream(session.profile?.stream)..sort();
    // a saved subject that this stream does not show cannot be unticked here, so it is not sent back
    final chosen = {...?session.profile?.subjectsSelected}.where(all.contains).toSet();
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Your subjects'),
          content: SizedBox(
            width: double.maxFinite,
            child: ListView(shrinkWrap: true, children: [
              for (final s in all)
                CheckboxListTile(
                  value: chosen.contains(s),
                  title: Text(prettySubject(s)),
                  onChanged: (v) => set(() => v == true ? chosen.add(s) : chosen.remove(s)),
                ),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok == true && context.mounted) await _update(context, {'subjects_selected': chosen.toList()});
  }
}

class DeleteAccountScreen extends StatefulWidget {
  const DeleteAccountScreen({super.key});
  @override
  State<DeleteAccountScreen> createState() => _DeleteAccountScreenState();
}

class _DeleteAccountScreenState extends State<DeleteAccountScreen> {
  final pw = TextEditingController();
  bool busy = false;
  String? error;

  Future<void> _delete() async {
    final session = context.read<Session>();
    setState(() => (busy = true, error = null));
    try {
      await session.api.auth.deleteAccount(pw.text);
      await session.signOut();
    } catch (e) {
      if (mounted) setState(() => (error = errorMessage(e), busy = false));
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Delete account')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          const Text('This permanently deletes your account, your progress and your subscription. It cannot be undone.',
              style: TextStyle(fontSize: 16)),
          const SizedBox(height: 16),
          TextField(
              controller: pw,
              obscureText: true,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(labelText: 'Enter your password to confirm')),
          if (error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, style: const TextStyle(color: bad))),
          const SizedBox(height: 16),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: bad),
            onPressed: busy || pw.text.isEmpty ? null : _delete,
            child: Text(busy ? 'Deleting…' : 'Delete my account'),
          ),
        ]),
      );
}
