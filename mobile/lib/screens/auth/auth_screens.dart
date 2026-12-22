// Log in, sign up and reset a password (frontend/src/pages/auth/*). A reset code is sent to the student's email or
// linked Telegram account, the same as on the web.
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../state/session.dart';
import '../../ui/brand_logos.dart';
import '../../ui/promo_buttons.dart';
import '../../ui/theme.dart';

/// The shortest password the backend accepts (backend/config/constants.py PASSWORD_MIN_LENGTH).
const passwordMinLength = 4;

class _AuthFrame extends StatelessWidget {
  const _AuthFrame({required this.title, required this.subtitle, required this.children, this.onBack});
  final String title, subtitle;
  final List<Widget> children;

  /// When set, an app bar with a back arrow, so the arrow on screen does the same as Android's Back.
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.white,
        appBar: onBack == null
            ? null
            : AppBar(backgroundColor: Colors.white, leading: IconButton(icon: const Icon(Icons.arrow_back), tooltip: 'Back', onPressed: onBack)),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 36, 24, 24),
            children: [
              Container(
                width: 56,
                height: 56,
                decoration: BoxDecoration(color: brand, borderRadius: BorderRadius.circular(16)),
                child: const Icon(Icons.school, color: Colors.white, size: 30),
              ),
              const SizedBox(height: 20),
              Text(title, style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: ink)),
              const SizedBox(height: 6),
              Text(subtitle, style: const TextStyle(fontSize: 15, color: muted)),
              const SizedBox(height: 28),
              ...children,
            ],
          ),
        ),
      );
}

class _Error extends StatelessWidget {
  const _Error(this.message);
  final String? message;
  @override
  Widget build(BuildContext context) => message == null
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Text(message!, style: const TextStyle(color: bad)),
        );
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final id = TextEditingController(), pw = TextEditingController();
  String? error;
  bool busy = false, hide = true;

  Future<void> _submit() async {
    if (id.text.trim().isEmpty || pw.text.isEmpty) return setState(() => error = 'Enter your email and password.');
    setState(() => (busy = true, error = null));
    final session = context.read<Session>();
    try {
      await session.signIn(await session.api.auth.login(id.text.trim(), pw.text));
    } catch (e) {
      if (mounted) setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => _AuthFrame(
        title: 'Welcome back',
        subtitle: 'Log in to keep preparing for your exams.',
        children: [
          TextField(
              controller: id,
              keyboardType: TextInputType.emailAddress,
              autofillHints: const [AutofillHints.email],
              decoration: const InputDecoration(labelText: 'Email')),
          const SizedBox(height: 12),
          TextField(
            controller: pw,
            obscureText: hide,
            onSubmitted: (_) => _submit(),
            decoration: InputDecoration(
                labelText: 'Password',
                suffixIcon: IconButton(icon: Icon(hide ? Icons.visibility : Icons.visibility_off), onPressed: () => setState(() => hide = !hide))),
          ),
          const SizedBox(height: 12),
          _Error(error),
          // right under a wrong-password message, where a student who forgot it looks next
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(onPressed: () => context.push('/forgot-password'), child: const Text('Forgot password?')),
          ),
          FilledButton(onPressed: busy ? null : _submit, child: Text(busy ? 'Logging in…' : 'Log in')),
          const SizedBox(height: 16),
          TextButton(onPressed: () => context.go('/signup'), child: const Text("New here? Create an account")),
        ],
      );
}

class SignupScreen extends StatefulWidget {
  const SignupScreen({super.key});
  @override
  State<SignupScreen> createState() => _SignupScreenState();
}

class _SignupScreenState extends State<SignupScreen> {
  final name = TextEditingController(), id = TextEditingController(), pw = TextEditingController(), ref = TextEditingController();
  int grade = 12;
  String? error;
  bool busy = false, hide = true;
  bool showInvite = false; // the invite code field opens only when asked for, so nobody thinks they need one

  Future<void> _submit() async {
    final email = id.text.trim();
    if (!RegExp(r'^\S+@\S+\.\S+$').hasMatch(email)) return setState(() => error = 'Enter your email address, like name@gmail.com.');
    if (pw.text.length < passwordMinLength) return setState(() => error = 'Use at least $passwordMinLength characters for your password.');
    setState(() => (busy = true, error = null));
    final session = context.read<Session>();
    try {
      await session.signIn(await session.api.auth.signup(
        email: email,
        password: pw.text,
        fullName: name.text.trim().isEmpty ? null : name.text.trim(),
        grade: grade,
        referralCode: ref.text.trim(),
      ));
    } catch (e) {
      if (mounted) setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => _AuthFrame(
        title: 'Create your account',
        subtitle: 'Free to start. Practise real Grade 12 national exam questions.',
        children: [
          TextField(
              controller: name,
              textCapitalization: TextCapitalization.words,
              decoration: const InputDecoration(labelText: 'Your name', helperText: 'So we can greet you. You can skip this.')),
          const SizedBox(height: 12),
          TextField(
              controller: id,
              keyboardType: TextInputType.emailAddress,
              autofillHints: const [AutofillHints.email],
              decoration: const InputDecoration(
                  labelText: 'Email', helperMaxLines: 2, helperText: 'Use an email you can open: we send the code there if you forget your password. '
                      'After you connect Telegram, you can get the code there too.')),
          const SizedBox(height: 12),
          TextField(
            controller: pw,
            obscureText: hide,
            decoration: InputDecoration(
                labelText: 'Password',
                helperText: 'At least $passwordMinLength letters or numbers',
                suffixIcon: IconButton(icon: Icon(hide ? Icons.visibility : Icons.visibility_off), onPressed: () => setState(() => hide = !hide))),
          ),
          const SizedBox(height: 16),
          const Text('Your grade', style: TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 8),
          SegmentedButton<int>(
            segments: [for (final g in [9, 10, 11, 12]) ButtonSegment(value: g, label: Text('$g'))],
            selected: {grade},
            onSelectionChanged: (s) => setState(() => grade = s.first),
          ),
          const SizedBox(height: 8),
          if (showInvite)
            TextField(controller: ref, decoration: const InputDecoration(labelText: 'Invite code'))
          else
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(onPressed: () => setState(() => showInvite = true), child: const Text('Have an invite code?')),
            ),
          const SizedBox(height: 16),
          _Error(error),
          FilledButton(onPressed: busy ? null : _submit, child: Text(busy ? 'Creating…' : 'Create account')),
          const SizedBox(height: 16),
          TextButton(onPressed: () => context.go('/login'), child: const Text('Already have an account? Log in')),
          TextButton(
            onPressed: () => openExternal(Uri.parse('$webBaseUrl/privacy')),
            child: const Text('By creating an account you agree to our privacy policy', style: TextStyle(fontSize: 14)),
          ),
        ],
      );
}

class ForgotPasswordScreen extends StatefulWidget {
  const ForgotPasswordScreen({super.key});
  @override
  State<ForgotPasswordScreen> createState() => _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends State<ForgotPasswordScreen> {
  final id = TextEditingController(), code = TextEditingController(), pw = TextEditingController();
  bool sent = false, busy = false;
  bool codeOnTelegram = false; // the code went to Telegram too: the message above the code box shows the Telegram logo
  bool noChannel = false; // no email and no Telegram on the account: only support can help
  String? error, info;

  Future<void> _request() async {
    setState(() => (busy = true, error = null, noChannel = false));
    final session = context.read<Session>();
    try {
      final res = await session.api.auth.requestPasswordReset(id.text.trim());
      setState(() {
        switch (res.status) {
          case 'code_sent':
            sent = true;
            codeOnTelegram = res.channels.contains('telegram');
            info = res.channels.length == 2
                ? 'We sent a code to your email and your Telegram. Enter it below.'
                : res.channels.contains('email')
                    ? "We sent a code to your email. Check your spam folder if you don't see it."
                    : 'We sent a code to your Telegram. Enter it below.';
          case 'email_busy':
            error = "We can't send email right now because many students are resetting passwords today. "
                'Please try again in a few hours, or link your Telegram account to get codes there.';
          case 'too_many':
            error = "You've asked for several codes in the last hour. Please wait an hour and try again.";
          default:
            noChannel = true;
            error = "This account has no email and no linked Telegram, so we can't send a code. "
                'Ask for help in our Telegram channel.';
        }
      });
    } catch (e) {
      setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> _confirm() async {
    if (pw.text.length < passwordMinLength) return setState(() => error = 'Use at least $passwordMinLength characters for your password.');
    setState(() => (busy = true, error = null));
    final session = context.read<Session>();
    try {
      await session.signIn(await session.api.auth.confirmPasswordReset(id.text.trim(), code.text.trim(), pw.text));
    } catch (e) {
      if (mounted) setState(() => error = errorMessage(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => _AuthFrame(
        title: 'Reset your password',
        subtitle: 'We send a code to your email or your linked Telegram.',
        onBack: () => context.canPop() ? context.pop() : context.go('/login'),
        children: [
          TextField(controller: id, enabled: !sent, keyboardType: TextInputType.emailAddress, decoration: const InputDecoration(labelText: 'Email')),
          const SizedBox(height: 12),
          if (sent) ...[
            if (info != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  if (codeOnTelegram) const Padding(padding: EdgeInsets.only(right: 8), child: TelegramLogo()),
                  Expanded(child: Text(info!, style: const TextStyle(color: brandDark))),
                ]),
              ),
            TextField(controller: code, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Code')),
            const SizedBox(height: 12),
            TextField(
                controller: pw,
                obscureText: true,
                decoration: const InputDecoration(labelText: 'New password', helperText: 'At least $passwordMinLength letters or numbers')),
            const SizedBox(height: 16),
          ],
          _Error(error),
          if (noChannel) ...[const PromoButton.telegramGroup(), const SizedBox(height: 12)],
          FilledButton(
            onPressed: busy ? null : (sent ? _confirm : _request),
            child: Text(busy ? 'Please wait…' : sent ? 'Set new password' : 'Send code'),
          ),
          // the email can be slow or land in spam: a student who never got it can ask again
          if (sent) TextButton(onPressed: busy ? null : _request, child: const Text('Send a new code')),
          TextButton(onPressed: () => context.go('/login'), child: const Text('Back to log in')),
        ],
      );
}
