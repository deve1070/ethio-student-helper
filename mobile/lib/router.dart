// Routes mirror the web app's paths (frontend/src/App.tsx), so study-plan task links and shared links mean the same
// thing on both. Five tabs, the same as the web app: Home, Textbook (practice), Exams, Progress, Profile.
// The group practice ranks open from Progress, as on the web.
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import 'api/models.dart' show examSectionLabels;
import 'screens/account/account_screens.dart';
import 'screens/auth/auth_screens.dart';
import 'screens/esslce/esslce_screens.dart';
import 'screens/home/home_screens.dart';
import 'screens/onboarding/onboarding_screen.dart';
import 'screens/practice/practice_screens.dart';
import 'state/session.dart';

const _publicPaths = {'/login', '/signup', '/forgot-password'};

GoRouter buildRouter(Session session) => GoRouter(
      refreshListenable: session,
      initialLocation: '/',
      redirect: (context, state) {
        final path = state.matchedLocation;
        if (!session.ready) return path == '/splash' ? null : '/splash';
        if (!session.signedIn) return _publicPaths.contains(path) ? null : '/login';
        if (session.profile?.onboardingCompleted != true) return path == '/onboarding' ? null : '/onboarding';
        if (_publicPaths.contains(path) || path == '/onboarding' || path == '/splash') return '/';
        return null;
      },
      routes: [
        GoRoute(path: '/splash', builder: (_, _) => const Scaffold(body: Center(child: CircularProgressIndicator()))),
        GoRoute(path: '/login', builder: (_, _) => const LoginScreen()),
        GoRoute(path: '/signup', builder: (_, _) => const SignupScreen()),
        GoRoute(path: '/forgot-password', builder: (_, _) => const ForgotPasswordScreen()),
        GoRoute(path: '/onboarding', builder: (_, _) => const OnboardingScreen()),
        StatefulShellRoute.indexedStack(
          builder: (context, state, shell) => _Shell(shell: shell),
          branches: [
            StatefulShellBranch(routes: [GoRoute(path: '/', builder: (_, _) => const HomeScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/practice', builder: (_, _) => const PracticeSubjectsScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/exams', builder: (_, _) => const ExamSectionsScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/progress', builder: (_, _) => const ProgressScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/profile', builder: (_, _) => const ProfileScreen())]),
          ],
        ),
        GoRoute(path: '/explain', builder: (_, _) => const ExplainScreen()),
        GoRoute(path: '/leaderboard', builder: (_, _) => const LeaderboardScreen()),
        GoRoute(path: '/mistakes', builder: (_, _) => const MistakesScreen()),
        GoRoute(path: '/study-plan', builder: (_, _) => const StudyPlanScreen()),
        GoRoute(path: '/subscription', builder: (_, _) => const SubscriptionScreen()),
        GoRoute(path: '/subscribe', builder: (_, _) => const BuyScreen()),
        GoRoute(path: '/delete-account', builder: (_, _) => const DeleteAccountScreen()),
        GoRoute(path: '/notes', builder: (_, _) => const NotesSubjectsScreen()),
        GoRoute(path: '/notes/:subject', builder: (_, s) => NotesUnitsScreen(subject: s.pathParameters['subject']!)),
        GoRoute(
            path: '/notes/:subject/:unit',
            builder: (_, s) => NoteDetailScreen(subject: s.pathParameters['subject']!, unit: s.pathParameters['unit']!)),
        GoRoute(path: '/practice/:subject', builder: (_, s) => PracticeUnitsScreen(subject: s.pathParameters['subject']!)),
        GoRoute(
            path: '/practice/:subject/session',
            builder: (_, s) => PracticeSessionScreen(
                subject: s.pathParameters['subject']!, units: s.uri.queryParameters['units']?.split('|'))),
        // ESSLCE, model and pilot exams: one section each, never mixed. An unknown kind goes back to the section list.
        GoRoute(
          path: '/exams/:kind',
          redirect: (_, s) => examSectionLabels.containsKey(s.pathParameters['kind']) ? null : '/exams',
          builder: (_, s) => EsslceSubjectsScreen(kind: s.pathParameters['kind']!),
          routes: [
            GoRoute(
                path: ':subject',
                builder: (_, s) => EsslceModeScreen(kind: s.pathParameters['kind']!, subject: s.pathParameters['subject']!)),
            GoRoute(
                path: ':subject/papers',
                builder: (_, s) => EsslcePapersScreen(kind: s.pathParameters['kind']!, subject: s.pathParameters['subject']!)),
            GoRoute(
                path: ':subject/units',
                builder: (_, s) => EsslceUnitsScreen(kind: s.pathParameters['kind']!, subject: s.pathParameters['subject']!)),
            GoRoute(
                path: ':subject/start',
                builder: (_, s) => EsslceCoverScreen(
                    kind: s.pathParameters['kind']!,
                    subject: s.pathParameters['subject']!,
                    paperId: int.parse(s.uri.queryParameters['paperId'] ?? '0'))),
            GoRoute(
                path: ':subject/session',
                builder: (_, s) => EsslceSessionScreen(
                    kind: s.pathParameters['kind']!, subject: s.pathParameters['subject']!, params: s.uri.queryParameters)),
            GoRoute(
                path: ':subject/summary',
                builder: (_, s) => EsslceSummaryScreen(
                    kind: s.pathParameters['kind']!,
                    subject: s.pathParameters['subject']!,
                    data: s.extra as Map<String, dynamic>?)),
          ],
        ),
      ],
    );

class _Shell extends StatelessWidget {
  const _Shell({required this.shell});
  final StatefulNavigationShell shell;

  // Android Back on any tab but Home goes to Home; on Home it leaves the app as usual.
  @override
  Widget build(BuildContext context) => PopScope(
        canPop: shell.currentIndex == 0,
        onPopInvokedWithResult: (didPop, _) {
          if (!didPop) shell.goBranch(0);
        },
        child: Scaffold(
          body: shell,
          bottomNavigationBar: NavigationBar(
            selectedIndex: shell.currentIndex,
            onDestinationSelected: (i) => shell.goBranch(i, initialLocation: i == shell.currentIndex),
            destinations: const [
              NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Home'),
              NavigationDestination(icon: Icon(Icons.fact_check_outlined), selectedIcon: Icon(Icons.fact_check), label: 'Textbook'),
              NavigationDestination(icon: Icon(Icons.school_outlined), selectedIcon: Icon(Icons.school), label: 'Exams'),
              NavigationDestination(icon: Icon(Icons.bar_chart_outlined), selectedIcon: Icon(Icons.bar_chart), label: 'Progress'),
              NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Profile'),
            ],
          ),
        ),
      );
}
