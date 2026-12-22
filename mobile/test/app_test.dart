// Widget tests against a fake backend (package:http/testing MockClient answering the /v1 routes the screens call).
import 'dart:convert';

import 'package:esh_student/api/client.dart';
import 'package:esh_student/api/esh_api.dart';
import 'package:esh_student/api/models.dart';
import 'package:esh_student/main.dart';
import 'package:esh_student/screens/auth/auth_screens.dart';
import 'package:esh_student/screens/esslce/esslce_screens.dart' show SavedExam;
import 'package:esh_student/screens/onboarding/onboarding_screen.dart';
import 'package:esh_student/state/session.dart';
import 'package:esh_student/ui/math_text.dart';
import 'package:esh_student/ui/promo_buttons.dart';
import 'package:flutter/material.dart';
import 'package:flutter_math_fork/flutter_math.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';

class MemoryStore implements LocalStore {
  final values = <String, String>{};
  String? get token => values[Session.tokenKey];
  @override
  Future<String?> read(String key) async => values[key];
  @override
  Future<void> write(String key, String? value) async => value == null ? values.remove(key) : values[key] = value;
}

const profile = {
  'user_id': 'u1',
  'full_name': 'Abebe Kebede',
  'phone_number': '0911000000',
  'grade_level': 12,
  'stream': 'natural_science',
  'subjects_selected': ['chemistry'],
  'onboarding_completed': true,
  'referral_code': 'ABC123',
  'invite_link': 'https://app.example.org/signup?ref=ABC123&src=invite',
  'telegram_linked': false,
  'nudges_off': false,
};

final papers = [
  {'id': 1, 'title': 'Chemistry National Exam 2015 E.C.', 'exam_kind': 'national', 'ready_for_students': 80, 'duration_minutes': 150},
  {'id': 2, 'title': 'Chemistry Pilot Exam 2016 E.C. (booklet 016)', 'exam_kind': 'pilot', 'ready_for_students': 80},
  {'id': 3, 'title': 'Chemistry Model Exam 2015 E.C. (Addis Ababa Education Bureau)', 'exam_kind': 'model', 'ready_for_students': 79},
];

final question = {
  'id': 41,
  'item_no': 7,
  'paper_title': 'Chemistry National Exam 2015 E.C.',
  'exam_kind': 'national',
  'year_ec': 2015,
  'stem': 'Which noble gas is in period 2?',
  'options': ['Argon', 'Neon', 'Helium', 'Krypton'],
};

final calls = <String>[];

http.Response json(Object body, [int status = 200]) =>
    http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json'});

MockClient fakeBackend() => MockClient((req) async {
      final path = req.url.path;
      calls.add('${req.method} $path');
      switch (path) {
        case '/v1/auth/login':
          final body = jsonDecode(req.body) as Map;
          return body['password'] == 'secret123'
              ? json({'access_token': 't0k', 'token_type': 'bearer', 'user_id': 'u1'})
              : json({'detail': 'Wrong email or password. Check them and try again, or tap Forgot password.'}, 401);
        case '/v1/auth/me':
          return json(profile);
        case '/v1/auth/telegram-link-code':
          return json({'url': 'https://t.me/esh_bot?start=link_abc', 'expires_in_seconds': 900});
        case '/v1/explain':
          return json({'detail': {'message': 'You have used all 8 free uses. Get Premium for unlimited use for a full year.', 'used': 8, 'quota': 8}}, 402);
        case '/v1/practice/subjects':
          return json({'grade': 12, 'subjects': [{'subject': 'chemistry', 'questions': 10}]});
        case '/v1/esslce/subjects':
          return json({'detail': null}, 503);
        case '/v1/me/entitlement':
          return json({'has_active_subscription': false, 'free_actions_used': 1, 'free_actions_quota': 5});
        case '/v1/referrals/payouts':
          return json({'reward_per_referral_etb': 50, 'paid_referrals': 0, 'earned_etb': 0, 'paid_etb': 0,
            'pending_etb': 0, 'available_etb': 0, 'requests': []});
        case '/v1/auth/password-reset/request':
          final id = (jsonDecode(req.body) as Map)['identifier'];
          return id == 'busy@example.com'
              ? json({'status': 'email_busy', 'channels': []})
              : json({'status': 'code_sent', 'channels': ['email']});
        case '/v1/study-plan/week':
          return json({'detail': 'no plan'}, 404);
        case '/v1/progress/streak':
          return json({'streak_days': 3});
        case '/v1/esslce/review-count':
          return json({'total': 0, 'subjects': []});
        case '/v1/progress/readiness':
          return json({'exam_date': null, 'days_left': null, 'subjects': []});
        case '/v1/esslce/papers':
          final kind = req.url.queryParameters['kind'];
          return json({'subject': 'chemistry', 'papers': [for (final p in papers) if (p['exam_kind'] == kind) p]});
        case '/v1/esslce/next':
          calls.add('next kind=${(jsonDecode(req.body) as Map)['kind']}');
          return json({'paper_id': null, 'questions': [question]});
        case '/v1/esslce/answer':
          return json({
            'is_correct': false,
            'correct_indices': [1],
            'answer_note': null,
            'explanation': 'Neon has two electron shells.',
            'supporting_quote': null,
            'explanation_image_base64': null,
            'why_wrong': {'chosen_index': 0, 'tempting': 'Both are noble gases.', 'wrong': 'Argon is in period 3.'},
          });
      }
      return json({'detail': 'not found'}, 404);
    });

Future<Session> startApp(WidgetTester tester, {String? token}) async {
  final store = MemoryStore();
  if (token != null) store.values[Session.tokenKey] = token;
  final session = Session(EshApi(ApiClient(inner: fakeBackend())), store);
  await session.restore();
  await tester.pumpWidget(EshApp(session: session));
  await tester.pumpAndSettle();
  return session;
}

void main() {
  setUp(calls.clear);

  testWidgets('a signed-out student lands on login; a wrong password shows the backend message; the right one opens Home',
      (tester) async {
    final session = await startApp(tester);
    expect(find.text('Welcome back'), findsOneWidget);
    await tester.enterText(find.byType(TextField).at(0), '0911000000');
    await tester.enterText(find.byType(TextField).at(1), 'wrong');
    await tester.tap(find.text('Log in'));
    await tester.pumpAndSettle();
    expect(find.text('Wrong email or password. Check them and try again, or tap Forgot password.'), findsOneWidget);
    await tester.enterText(find.byType(TextField).at(1), 'secret123');
    await tester.tap(find.text('Log in'));
    await tester.pumpAndSettle();
    expect(find.text('Hi, Abebe'), findsOneWidget);
    expect(find.text('3-day streak'), findsOneWidget);
    expect((session.store as MemoryStore).token, 't0k');
  });

  testWidgets('the Exams tab lists the ESSLCE, model and pilot sections, and each lists only its own papers', (tester) async {
    final session = await startApp(tester, token: 't0k');
    expect(session.signedIn, isTrue);
    await tester.tap(find.text('Past exams'));
    await tester.pumpAndSettle();
    expect(find.text('ESSLCE exams'), findsOneWidget);
    expect(find.text('Model exams'), findsOneWidget);
    expect(find.text('Pilot exams'), findsOneWidget);
    final router = (tester.widget(find.byType(MaterialApp)) as MaterialApp).routerConfig!;
    (router as dynamic).push('/exams/national/chemistry/papers');
    await tester.pumpAndSettle();
    expect(find.text('Chemistry National Exam 2015 E.C.'), findsOneWidget);
    expect(find.textContaining('Model Exam 2015'), findsNothing);
    (router as dynamic).push('/exams/model/chemistry/papers');
    await tester.pumpAndSettle();
    expect(find.text('Chemistry Model Exam 2015 E.C. (Addis Ababa Education Bureau)'), findsOneWidget);
    expect(find.text('Chemistry National Exam 2015 E.C.'), findsNothing);
  });

  testWidgets('practice: a wrong answer marks both options, says why the pick looked right, and explains', (tester) async {
    tester.view.physicalSize = const Size(1080, 3600); // a phone-wide screen tall enough to build the whole explanation
    addTearDown(tester.view.reset);
    await startApp(tester, token: 't0k');
    final router = (tester.widget(find.byType(MaterialApp)) as MaterialApp).routerConfig!;
    (router as dynamic).push('/exams/national/chemistry/session?mode=practice');
    await tester.pumpAndSettle();
    expect(find.text('Chemistry National Exam 2015 E.C. · Question 7'), findsOneWidget);
    await tester.tap(find.text('Argon'));
    await tester.pumpAndSettle();
    expect(find.text('Not quite'), findsOneWidget);
    expect(find.byIcon(Icons.cancel), findsWidgets);
    expect(find.byIcon(Icons.check_circle), findsOneWidget);
    expect(find.text('Why A looked right'), findsOneWidget);
    expect(find.textContaining('Neon has two electron shells.'), findsOneWidget);
    expect(calls, contains('POST /v1/esslce/answer'));
    expect(calls, contains('next kind=national'));
    expect(find.text('Finish'), findsOneWidget);
  });

  testWidgets('forgot password: says where the code went, or that email is busy', (tester) async {
    await startApp(tester);
    await tester.tap(find.text('Forgot password?'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'busy@example.com');
    await tester.tap(find.text('Send code'));
    await tester.pumpAndSettle();
    expect(find.textContaining("can't send email right now"), findsOneWidget);
    await tester.enterText(find.byType(TextField).first, 'abebe@example.com');
    await tester.tap(find.text('Send code'));
    await tester.pumpAndSettle();
    expect(find.textContaining('We sent a code to your email.'), findsOneWidget);
    expect(find.text('Set new password'), findsOneWidget);
  });

  testWidgets('the subscription screen shows the invite link with copy and share', (tester) async {
    await startApp(tester, token: 't0k');
    final router = (tester.widget(find.byType(MaterialApp)) as MaterialApp).routerConfig!;
    (router as dynamic).push('/subscription');
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Share invite link'), 200);
    expect(find.text('https://app.example.org/signup?ref=ABC123&src=invite'), findsOneWidget);
    expect(find.byTooltip('Copy invite link'), findsOneWidget);
    expect(find.text('ABC123'), findsOneWidget);
  });

  test('a table stored one row per line is split out of the text', () {
    final parts = splitTables('The data:\n| Experiment | [A] | Rate |\n| 1 | 0.5 | 10 |\nWhat is the rate law?');
    expect(parts[0], 'The data:');
    expect(parts[1], [
      ['Experiment', '[A]', 'Rate'],
      ['1', '0.5', '10'],
    ]);
    expect(parts[2], 'What is the rate law?');
    expect(splitTables('Abel: hi\nBonsa: ______'), ['Abel: hi\nBonsa: ______']);
  });

  testWidgets('a stem with a table renders a Table', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(body: MathText('Data:\n| x | y |\n| 1 | \\(2^3\\) |\nFind y.')),
    ));
    expect(find.byType(Table), findsOneWidget);
    expect(find.byType(Math), findsOneWidget);
    expect(find.text('Find y.', findRichText: true), findsOneWidget);
  });

  testWidgets('MathText renders inline and display LaTeX and keeps plain text and bold', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(body: MathText(r'The area is \(\pi r^2\) and **always** positive: \[A = \pi r^2\] done.')),
    ));
    expect(find.byType(Math), findsNWidgets(2));
    expect(find.textContaining('The area is', findRichText: true), findsOneWidget);
    expect(find.textContaining('done.', findRichText: true), findsOneWidget);
  });

  testWidgets('a printed blank shows its underscores without the LaTeX backslashes; emphasis and formulas still work', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(body: MathText(r'She _\_\_\_ home **at \_\_ once**. See *Homo erectus*, 2 * 3 * 4, \(5\%\).')),
    ));
    expect(find.textContaining('She ____ home at __ once. See Homo erectus, 2 * 3 * 4,', findRichText: true), findsOneWidget);
    expect(tester.widget<Math>(find.byType(Math)).ast, isNotNull);
    expect(unescapeText(r'a \_\_ b'), 'a __ b');
  });

  testWidgets('signup asks for an email, not a phone number, and accepts a 4-character password', (tester) async {
    tester.view.physicalSize = const Size(1080, 3000); // tall enough that the button stays built below the error line
    addTearDown(tester.view.reset);
    Map<String, dynamic>? sent;
    final session = Session(
        EshApi(ApiClient(inner: MockClient((r) async {
          if (r.url.path == '/v1/auth/signup') sent = jsonDecode(r.body) as Map<String, dynamic>;
          return http.Response('{"detail": "stop here"}', 400, headers: {'content-type': 'application/json'});
        }))),
        MemoryStore());
    await tester.pumpWidget(ChangeNotifierProvider.value(value: session, child: const MaterialApp(home: SignupScreen())));
    Future<void> submit(String id, String pw) async {
      await tester.enterText(find.byType(TextField).at(1), id);
      await tester.enterText(find.byType(TextField).at(2), pw);
      await tester.ensureVisible(find.text('Create account'));
      await tester.tap(find.text('Create account'));
      await tester.pumpAndSettle();
    }

    await submit('0911000000', 'abcd');
    expect(sent, isNull);
    expect(find.textContaining('Enter your email address'), findsOneWidget);
    await submit('abel@example.com', 'abcd');
    expect(sent!['email'], 'abel@example.com');
    expect(sent!.containsKey('phone_number'), isFalse);
  });

  testWidgets('onboarding: a subject picked before switching stream is not sent with the new stream', (tester) async {
    final bodies = <Map<String, dynamic>>[];
    http.Response ok(Object o) => http.Response(jsonEncode(o), 200, headers: {'content-type': 'application/json'});
    final session = Session(
        EshApi(ApiClient(inner: MockClient((r) async {
          if (r.method == 'PATCH') {
            bodies.add(jsonDecode(r.body) as Map<String, dynamic>);
            return ok(profile);
          }
          return ok({
            'common': ['mathematics'],
            'natural_only': ['biology'],
            'social_only': ['history'],
          });
        }))),
        MemoryStore());
    session.setProfile(Profile({...profile, 'stream': 'natural_science', 'subjects_selected': ['biology'], 'onboarding_completed': false}));
    await tester.pumpWidget(ChangeNotifierProvider.value(value: session, child: const MaterialApp(home: OnboardingScreen())));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Social Science'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    expect(find.text('Biology'), findsNothing);
    await tester.tap(find.text('History'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    expect(bodies, [
      {'stream': 'social_science'},
      {'subjects_selected': ['history']},
    ]);
  });

  test('server errors become plain sentences: the paywall object, server failures, rate limits, form errors', () {
    expect(detailText(402, {'message': 'You have used all 8 free uses.', 'used': 8}), 'You have used all 8 free uses.');
    expect(detailText(401, 'Wrong email or password.'), 'Wrong email or password.');
    expect(detailText(500, null), startsWith('Our server has a problem'));
    expect(detailText(429, null), startsWith('Too many tries'));
    expect(detailText(422, [{'msg': 'value is not a valid email address'}]), 'Please check what you typed and try again.');
  });

  RouterConfig<Object> routerOf(WidgetTester tester) => (tester.widget(find.byType(MaterialApp)) as MaterialApp).routerConfig!;

  testWidgets('Android Back on another tab goes to Home instead of closing the app', (tester) async {
    await startApp(tester, token: 't0k');
    await tester.tap(find.text('Leaders'));
    await tester.pumpAndSettle();
    expect(find.text('Leaderboard'), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Hi, Abebe'), findsOneWidget);
  });

  testWidgets('Android Back in a full exam asks first; Stay keeps the exam, Leave exam closes it', (tester) async {
    await startApp(tester, token: 't0k');
    (routerOf(tester) as dynamic).push('/exams/national/chemistry/session?mode=exam&paperId=1');
    await tester.pumpAndSettle();
    expect(find.text('Which noble gas is in period 2?'), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Leave the exam?'), findsOneWidget);
    await tester.tap(find.text('Stay'));
    await tester.pumpAndSettle();
    expect(find.text('Which noble gas is in period 2?'), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Leave exam'));
    await tester.pumpAndSettle();
    expect(find.text('Which noble gas is in period 2?'), findsNothing);
    expect(find.text('Hi, Abebe'), findsOneWidget);
  });

  testWidgets('a full exam is kept on the phone after each answer, so it can be continued', (tester) async {
    final session = await startApp(tester, token: 't0k');
    (routerOf(tester) as dynamic).push('/exams/national/chemistry/session?mode=exam&paperId=1');
    await tester.pumpAndSettle();
    await tester.tap(find.text('Neon'));
    await tester.pumpAndSettle();
    final saved = await SavedExam.read(session.store, 1);
    expect(saved!.picks, {41: 1});
    expect(saved.answers[41]!['correct_indices'], [1]);
  });

  testWidgets('Android Back on onboarding step 2 goes back to step 1', (tester) async {
    http.Response ok(Object o) => http.Response(jsonEncode(o), 200, headers: {'content-type': 'application/json'});
    final session = Session(
        EshApi(ApiClient(inner: MockClient((r) async => r.method == 'PATCH'
            ? ok(profile)
            : ok({'common': ['mathematics'], 'natural_only': ['biology'], 'social_only': ['history']})))),
        MemoryStore());
    session.setProfile(Profile({...profile, 'onboarding_completed': false}));
    await tester.pumpWidget(ChangeNotifierProvider.value(value: session, child: const MaterialApp(home: OnboardingScreen())));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    expect(find.text('Which subjects?'), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text("What's your stream?"), findsOneWidget);
  });

  testWidgets('Connect Telegram bot asks the server for a one-tap link and opens it; it is hidden once connected', (tester) async {
    final opened = <Uri>[];
    openExternal = (u) async {
      opened.add(u);
      return true;
    };
    tester.view.physicalSize = const Size(1080, 3000); // a phone-wide screen tall enough that the card is above the tabs
    addTearDown(tester.view.reset);
    final session = await startApp(tester, token: 't0k');
    await tester.tap(find.text('Connect Telegram bot'));
    await tester.pumpAndSettle();
    expect(calls, contains('POST /v1/auth/telegram-link-code'));
    expect(opened, [Uri.parse('https://t.me/esh_bot?start=link_abc')]);
    expect(session.awaitingTelegramLink, isTrue);
    session.setProfile(Profile({...profile, 'telegram_linked': true}));
    await tester.pumpAndSettle();
    expect(find.text('Connect Telegram bot'), findsNothing);
  });

  testWidgets('the paywall shows the server message and Get Premium, not "Payment Required"', (tester) async {
    tester.view.physicalSize = const Size(1080, 3000);
    addTearDown(tester.view.reset);
    final session = await startApp(tester, token: 't0k');
    expect(session.premium, isFalse); // the fake backend's entitlement: free plan
    (routerOf(tester) as dynamic).push('/explain');
    await tester.pumpAndSettle();
    expect(find.text('You have 4 free uses left.'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'What is a mole?');
    await tester.tap(find.text('Get answer'));
    await tester.pumpAndSettle();
    expect(find.text('You have used all 8 free uses. Get Premium for unlimited use for a full year.'), findsOneWidget);
    expect(find.text('Payment Required'), findsNothing);
    expect(find.text('Get Premium'), findsOneWidget);
  });

  testWidgets('My mistakes: a failed subject list shows Try again, not a spinner that never ends', (tester) async {
    await startApp(tester, token: 't0k');
    (routerOf(tester) as dynamic).push('/mistakes');
    await tester.pumpAndSettle();
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(find.textContaining('Our server has a problem'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
  });
}
