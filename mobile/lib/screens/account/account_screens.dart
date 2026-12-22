// Leaderboard, subscription and receipt payment, referrals, profile settings and account deletion
// (frontend/src/pages/leaderboard, payments, Profile.tsx, account/DeleteAccountPage.tsx).
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';

import '../../api/client.dart';
import '../../api/esh_api.dart';
import '../../api/models.dart';
import '../../state/session.dart';
import '../../ui/brand_logos.dart';
import '../../ui/promo_buttons.dart';
import '../../ui/theme.dart';
import '../../ui/official_sources.dart';
import '../../ui/widgets.dart';

EshApi _api(BuildContext c) => c.read<Session>().api;

class LeaderboardScreen extends StatelessWidget {
  const LeaderboardScreen({super.key});

  Widget _board(BuildContext context, Future<List<LeaderRow>> Function() load, String Function(LeaderRow) score) =>
      Loader<List<LeaderRow>>(
        load: load,
        builder: (context, rows, reload) => rows.isEmpty
            ? ListView(padding: const EdgeInsets.all(16), children: const [
                EmptyState('No one on the board yet', icon: Icons.emoji_events_outlined, subtitle: 'Answer the daily challenge on Telegram to get on it.'),
                PromoButton.telegramGroup(),
              ])
            : RefreshIndicator(
                onRefresh: () async => reload(),
                child: ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: rows.length + 1,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (context, n) {
                    if (n == 0) return const PromoButton.telegramGroup(why: 'Compete live every evening in the daily challenge.');
                    final i = n - 1;
                    return Card(
                    child: ListTile(
                      leading: CircleAvatar(
                        backgroundColor: i < 3 ? accent : brandSoft,
                        child: Text('${i + 1}', style: TextStyle(color: i < 3 ? Colors.white : brandDark, fontWeight: FontWeight.w700)),
                      ),
                      title: Text(rows[i].name),
                      trailing: Text(score(rows[i]), style: const TextStyle(fontWeight: FontWeight.w700)),
                    ),
                  );
                  },
                ),
              ),
      );

  @override
  Widget build(BuildContext context) => DefaultTabController(
        length: 2,
        child: Scaffold(
          appBar: AppBar(
            title: const Text('Group practice ranks'),
            bottom: const TabBar(tabs: [Tab(text: 'This week'), Tab(text: 'Most days studied')]),
          ),
          body: TabBarView(children: [
            _board(context, () => _api(context).leaderboard.weekly(), (r) => '${r.correct} correct of ${r.answered}'),
            _board(context, () => _api(context).leaderboard.consistency(), (r) => '${r.days} days'),
          ]),
        ),
      );
}

class SubscriptionScreen extends StatelessWidget {
  const SubscriptionScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Premium')),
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
                      Text(e.active ? 'Premium' : 'Free plan', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                    ]),
                    const SizedBox(height: 8),
                    if (e.active && e.expiresAt != null)
                      Text('Active until ${readableDate(context, e.expiresAt!)}', style: const TextStyle(color: muted, fontSize: 15)),
                    if (!e.active) ...[
                      Text('${e.used} of ${e.quota} free uses used.', style: const TextStyle(color: muted, fontSize: 15)),
                      const SizedBox(height: 12),
                      FilledButton(onPressed: () => context.push('/subscribe'), child: const Text('Get Premium (1 year)')),
                    ],
                  ]),
                ),
              ),
              if (refs != null) ...[
                const SectionTitle('Invite friends'),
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
                          child: Text('${r['amount_etb']} ETB · ${_methodName(r['method'])} · ${_payoutStatus(r['status'])}',
                              style: const TextStyle(color: muted, fontSize: 15)),
                        ),
                    ]),
                  ),
                ),
              ],
            ]);
          },
        ),
      );

  static String _methodName(Object? m) => m == 'cbe' ? 'CBE' : m == 'telebirr' ? 'Telebirr' : '$m';

  static String _payoutStatus(Object? s) => switch (s) {
        'pending' => 'Waiting',
        'paid' => 'Paid',
        'rejected' => 'Not approved',
        _ => '$s',
      };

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
  String? activeUntil; // after an approved receipt: the new end of Premium

  Future<void> _pick(ImageSource source) async {
    final f = await ImagePicker().pickImage(source: source, maxWidth: 2000, imageQuality: 85);
    if (f != null) setState(() => receipt = f);
  }

  Future<void> _submit() async {
    if (tx.text.trim().isEmpty || receipt == null) return setState(() => error = 'Type the transaction number and add the screenshot.');
    setState(() => (busy = true, error = null));
    try {
      final r = await _api(context).payments.submitReceipt(tx.text.trim(), await receipt!.readAsBytes(), receipt!.name);
      setState(() => result = r);
      if (r['status'] == 'completed' && mounted) {
        final session = context.read<Session>();
        await session.refreshProfile();
        final plan = await session.refreshPremium();
        if (mounted) setState(() => activeUntil = plan?.expiresAt);
      }
    } catch (e) {
      setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Get Premium')),
        body: result != null
            ? Padding(
                padding: const EdgeInsets.all(24),
                child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Icon(result!['status'] == 'completed' ? Icons.check_circle : Icons.schedule,
                      size: 56, color: result!['status'] == 'completed' ? good : accent),
                  const SizedBox(height: 12),
                  Text('${result!['message'] ?? ''}', textAlign: TextAlign.center, style: const TextStyle(fontSize: 16)),
                  if (activeUntil != null) ...[
                    const SizedBox(height: 10),
                    Text('Premium is active until ${readableDate(context, activeUntil!)}.',
                        textAlign: TextAlign.center, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: good)),
                  ],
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
                        Text('Step 1: Send ${c.subscriptionPriceEtb} ETB by Telebirr or CBE. One payment gives you a full year of '
                            'Premium.', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 16)),
                        const SizedBox(height: 10),
                        PaymentAccount(logo: 'assets/payments/telebirr.png', method: 'Telebirr', label: 'Phone number', number: c.telebirrNumber, name: c.accountName),
                        const SizedBox(height: 8),
                        PaymentAccount(
                            logo: 'assets/payments/cbe.png', method: 'CBE (Commercial Bank of Ethiopia)', label: 'Account number', number: c.cbeAccount, name: c.accountName),
                        const SizedBox(height: 10),
                        const Text('Step 2: Take a screenshot of the payment message.', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 16)),
                        const SizedBox(height: 10),
                        const Text('Step 3: Type the transaction number and add the screenshot below.',
                            style: TextStyle(fontWeight: FontWeight.w600, fontSize: 16)),
                      ]),
                    ),
                  ),
                  const SizedBox(height: 16),
                  TextField(
                      controller: tx,
                      decoration: const InputDecoration(
                          labelText: 'Transaction number (for example FT23...)', helperText: 'It is in the SMS or receipt from Telebirr or CBE.')),
                  const SizedBox(height: 12),
                  if (receipt != null)
                    ListTile(
                      leading: const Icon(Icons.image, color: brand),
                      title: Text(receipt!.name, maxLines: 1, overflow: TextOverflow.ellipsis),
                      trailing: IconButton(icon: const Icon(Icons.close), onPressed: () => setState(() => receipt = null)),
                    )
                  else
                    Row(children: [
                      Expanded(
                          child: OutlinedButton.icon(
                              onPressed: () => _pick(ImageSource.gallery), icon: const Icon(Icons.photo), label: const Text('Choose screenshot'))),
                      const SizedBox(width: 10),
                      Expanded(
                          child: OutlinedButton.icon(
                              onPressed: () => _pick(ImageSource.camera), icon: const Icon(Icons.photo_camera), label: const Text('Take photo'))),
                    ]),
                  if (error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, style: const TextStyle(color: bad))),
                  const SizedBox(height: 16),
                  FilledButton(onPressed: busy ? null : _submit, child: Text(busy ? 'Checking your receipt…' : 'Send receipt')),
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
    if (url != null) await openExternal(Uri.parse(url));
  }

  /// A mistaken tap must not log out a student who may not remember the password.
  Future<void> _confirmLogout(BuildContext context, Session session) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Log out?'),
        content: const Text('You will need your email and password to log in again.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Log out')),
        ],
      ),
    );
    if (ok == true) await session.signOut();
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
              Text(p.email ?? p.phoneNumber ?? '', style: const TextStyle(color: muted, fontSize: 15)),
              if (session.premium == true)
                Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: ActionChip(
                    avatar: const Icon(Icons.workspace_premium, color: Color(0xFF7C3AED)),
                    label: const Text('Premium'),
                    onPressed: () => context.push('/subscription'),
                  ),
                ),
            ]),
          ),
        ]),
        const SizedBox(height: 12),
        const PromoButton.premium(why: 'Free plan. Get Premium for unlimited use and explanations.'),
        const SectionTitle('Telegram'),
        const PromoButton.connectBot(why: 'Daily questions, reminders and password reset codes.'),
        if (p.telegramLinked)
          Card(
            child: ListTile(
              leading: const BotLogo(size: 32),
              title: const Text('Telegram bot connected'),
              trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                const Icon(Icons.check_circle, color: good),
                if (p.telegramBotUrl != null) ...[const SizedBox(width: 8), const Icon(Icons.open_in_new)],
              ]),
              onTap: p.telegramBotUrl == null ? null : () => _open(p.telegramBotUrl),
            ),
          ),
        const SizedBox(height: 10),
        const PromoButton.telegramGroup(),
        if (p.privateGroupUrl != null && p.telegramChannelUrl != null)
          TextButton.icon(onPressed: () => _open(p.telegramChannelUrl), icon: const TelegramLogo(size: 20), label: const Text('Follow our channel')),
        const SectionTitle('Study settings'),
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
              title: const Text('Subjects'),
              subtitle: Text(p.subjectsSelected.isEmpty ? 'Not set' : p.subjectsSelected.map(prettySubject).join(', ')),
              trailing: const Icon(Icons.edit_note),
              onTap: () => _pickSubjects(context),
            ),
            ListTile(
              title: const Text('Exam date'),
              subtitle: Text(p.examDate == null ? 'Not set' : readableDate(context, p.examDate!)),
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
            // the bot can only send tips to a student connected to it
            if (p.telegramLinked)
            SwitchListTile(
              secondary: const BotLogo(size: 32),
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
        const SectionTitle('More'),
        Card(
          child: ListTile(
              leading: const Icon(Icons.workspace_premium_outlined),
              title: const Text('Premium and invites'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => context.push('/subscription')),
        ),
        const SizedBox(height: 8),
        const OfficialSourcesCard(),
        const SizedBox(height: 16),
        OutlinedButton.icon(onPressed: () => _confirmLogout(context, session), icon: const Icon(Icons.logout), label: const Text('Log out')),
        TextButton(
          onPressed: () => openExternal(Uri.parse('$webBaseUrl/privacy')),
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
          const Text('This permanently deletes your account, your progress and your subscription. It cannot be undone. '
              'If you paid for Premium, the remaining time is lost.',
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

/// One place to send the money: the logo, the number, a Copy button and the name the account is registered to. The
/// logos are assets/payments/telebirr.png and cbe.png; until a logo file is there, the method's name is shown instead.
class PaymentAccount extends StatelessWidget {
  const PaymentAccount({super.key, required this.logo, required this.method, required this.label, required this.number, required this.name});
  final String logo, method, label, number, name;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(border: Border.all(color: const Color(0xFFE4E4E7)), borderRadius: BorderRadius.circular(12), color: Colors.white),
        child: Row(children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: Image.asset(logo, width: 52, height: 52, fit: BoxFit.contain,
                errorBuilder: (_, _, _) => Container(
                    width: 52,
                    height: 52,
                    color: const Color(0xFFF4F4F5),
                    alignment: Alignment.center,
                    child: Text(method.split(' ').first, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: muted)))),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(method, style: const TextStyle(fontWeight: FontWeight.w700)),
              Text(label, style: const TextStyle(color: muted, fontSize: 14)),
              SelectableText(number, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, letterSpacing: 0.5)),
              Text.rich(TextSpan(children: [
                const TextSpan(text: 'Name: '),
                TextSpan(text: name, style: const TextStyle(fontWeight: FontWeight.w700)),
              ])),
            ]),
          ),
          IconButton.outlined(
            tooltip: 'Copy',
            icon: const Icon(Icons.copy, size: 20),
            onPressed: () {
              Clipboard.setData(ClipboardData(text: number));
              showSnack(context, '$method number copied');
            },
          ),
        ]),
      );
}

