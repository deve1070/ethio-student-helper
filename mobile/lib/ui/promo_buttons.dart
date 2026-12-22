// The three buttons the app offers on many screens: Get Premium, join our Telegram group or channel, and connect the
// Telegram bot. One widget, so every screen shows the same look and the same words, and each button hides itself
// when it does not apply (Premium for a subscriber, Connect for a student already connected).
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api/client.dart';
import '../state/session.dart';
import 'theme.dart';
import 'widgets.dart';

/// Opens a link in its own app (Telegram, the browser). Tests replace it, since no browser runs there.
Future<bool> Function(Uri url) openExternal = (url) => launchUrl(url, mode: LaunchMode.externalApplication);

enum PromoKind { premium, telegramGroup, connectBot }

class PromoButton extends StatefulWidget {
  /// "Get Premium": opens the payment screen. Shown only once the server has said the student is on the free plan.
  const PromoButton.premium({super.key, this.why}) : kind = PromoKind.premium;

  /// "Join the daily challenge group" when the student's profile has the group link (subscribers), otherwise
  /// "Join our Telegram channel".
  const PromoButton.telegramGroup({super.key, this.why}) : kind = PromoKind.telegramGroup;

  /// "Connect Telegram bot": opens the bot, which links this account with no typing. Hidden once connected.
  const PromoButton.connectBot({super.key, this.why}) : kind = PromoKind.connectBot;

  final PromoKind kind;

  /// One short line above the button saying why it helps. With it, the button sits in a card.
  final String? why;

  @override
  State<PromoButton> createState() => _PromoButtonState();
}

class _PromoButtonState extends State<PromoButton> {
  bool busy = false;

  Future<void> _connect(Session session) async {
    setState(() => busy = true);
    try {
      final url = await session.api.auth.telegramLinkCode();
      session.awaitingTelegramLink = true;
      if (!await openExternal(Uri.parse(url)) && mounted) {
        showSnack(context, 'Telegram did not open. Install Telegram from the Play Store, then try again.');
      }
    } catch (e) {
      if (mounted) showSnack(context, errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget _frame(Widget button) {
    final why = widget.why;
    if (why == null) return button;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(why, style: const TextStyle(fontSize: 15, color: ink)),
          const SizedBox(height: 10),
          button,
        ]),
      ),
    );
  }

  // icon is an Icon, or the Telegram logo / bot picture (assets/brand/) on the Telegram buttons.
  Widget _button({required Widget icon, required Color color, required String label, required VoidCallback? onPressed}) =>
      OutlinedButton.icon(
        style: OutlinedButton.styleFrom(
          foregroundColor: color,
          side: BorderSide(color: color, width: 1.5),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
        ),
        onPressed: onPressed,
        icon: icon,
        label: Text(label),
      );

  Widget _telegram(String? url, {required bool group}) {
    if (url == null || url.isEmpty) return const SizedBox.shrink();
    return _frame(_button(
      icon: Image.asset('assets/brand/telegram.png', width: 24, height: 24),
      color: const Color(0xFF229ED9), // Telegram blue, so students recognise where the button goes
      label: group ? 'Join the daily challenge group' : 'Join our Telegram channel',
      onPressed: () => openExternal(Uri.parse(url)),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final session = context.watch<Session>();
    final p = session.profile;
    switch (widget.kind) {
      case PromoKind.premium:
        if (session.premium != false) return const SizedBox.shrink();
        return _frame(_button(
          icon: const Icon(Icons.workspace_premium),
          color: const Color(0xFF7C3AED),
          label: 'Get Premium',
          onPressed: () => context.push('/subscribe'),
        ));
      case PromoKind.connectBot:
        if (p == null || p.userId.isEmpty || p.telegramLinked) return const SizedBox.shrink();
        return _frame(_button(
          icon: Image.asset('assets/brand/telegram_bot.png', width: 24, height: 24),
          color: const Color(0xFF229ED9),
          label: busy ? 'Opening Telegram…' : 'Connect Telegram bot',
          onPressed: busy ? null : () => _connect(session),
        ));
      case PromoKind.telegramGroup:
        if (p?.privateGroupUrl != null) return _telegram(p!.privateGroupUrl, group: true);
        if (p?.telegramChannelUrl != null) return _telegram(p!.telegramChannelUrl, group: false);
        // Not logged in (forgot password) or an offline profile: the channel link comes from the public settings.
        return FutureBuilder(
          future: session.publicConfig(),
          builder: (context, snap) => _telegram(snap.data?.telegramChannelUrl, group: false),
        );
    }
  }
}
