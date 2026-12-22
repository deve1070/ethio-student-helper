// Every /v1 endpoint the app uses, grouped as in frontend/src/lib/api.ts.
import 'client.dart';
import 'models.dart';
import 'sse.dart';

class EshApi {
  EshApi(this.http);
  final ApiClient http;

  late final auth = AuthApi(http);
  late final esslce = EsslceApi(http);
  late final practice = PracticeApi(http);
  late final progress = ProgressApi(http);
  late final notes = NotesApi(http);
  late final studyPlan = StudyPlanApi(http);
  late final payments = PaymentsApi(http);
  late final leaderboard = LeaderboardApi(http);

  Future<ExplainResponse> explain(int grade, String subject, String question, void Function(String) onStage) async =>
      ExplainResponse.fromJson(
          await streamPost(http, '/v1/explain', {'grade': grade, 'subject': subject, 'question': question}, onStage));
}

class AuthApi {
  AuthApi(this.h);
  final ApiClient h;
  Future<PublicConfig> publicConfig() async => PublicConfig(await h.getCached('/v1/auth/public-config') as Json);
  Future<TokenResponse> signup({required String email, required String password, String? fullName, int? grade, String? referralCode}) async =>
      TokenResponse.fromJson(await h.post('/v1/auth/signup', {
        'email': email,
        'password': password,
        'full_name': ?fullName,
        'grade_level': ?grade,
        if (referralCode != null && referralCode.isNotEmpty) 'referral_code': referralCode,
        'signup_source': 'android_app',
      }) as Json);
  Future<TokenResponse> login(String identifier, String password) async =>
      TokenResponse.fromJson(await h.post('/v1/auth/login', {'identifier': identifier, 'password': password}) as Json);
  Future<StreamSubjects> streams() async => StreamSubjects.fromJson(await h.getCached('/v1/auth/streams') as Json);
  Future<Profile> me() async => Profile(await h.get('/v1/auth/me') as Json);
  Future<Profile> updateMe(Json body) async => Profile(await h.patch('/v1/auth/me', body) as Json);
  Future<void> deleteAccount(String password) => h.post('/v1/auth/me/delete', {'password': password});
  Future<PasswordResetRequest> requestPasswordReset(String identifier) async => PasswordResetRequest.fromJson(
      await h.post('/v1/auth/password-reset/request', {'identifier': identifier}) as Json);
  Future<TokenResponse> confirmPasswordReset(String identifier, String code, String newPassword) async =>
      TokenResponse.fromJson(await h.post('/v1/auth/password-reset/confirm',
          {'identifier': identifier, 'code': code, 'new_password': newPassword}) as Json);
  Future<List<School>> schools() async => listOf(await h.getCached('/v1/schools'), School.fromJson);
  Future<void> setTips(bool off) => h.post('/v1/growth/nudges-setting', {'off': off});
  /// The "Connect Telegram" link: opening it opens the bot, which links this account with no typing.
  Future<String> telegramLinkCode() async => (await h.post('/v1/auth/telegram-link-code') as Json)['url'] as String;
}

class EsslceApi {
  EsslceApi(this.h);
  final ApiClient h;
  // Every exam-bank read names its section (kind: national, model or pilot), so the three are never mixed.
  Future<List<SubjectCount>> subjects(String kind) async =>
      listOf((await h.getCached('/v1/esslce/subjects', {'kind': kind}) as Json)['subjects'], SubjectCount.fromJson);
  Future<List<EsslcePaper>> papers(String kind, String subject) async =>
      listOf((await h.getCached('/v1/esslce/papers', {'kind': kind, 'subject': subject}) as Json)['papers'], EsslcePaper.new);
  Future<EsslceCover> cover(int paperId) async => EsslceCover(await h.getCached('/v1/esslce/papers/$paperId/cover') as Json);
  Future<List<EsslceUnit>> units(String kind, String subject) async =>
      listOf((await h.getCached('/v1/esslce/units', {'kind': kind, 'subject': subject}) as Json)['units'], EsslceUnit.fromJson);
  Future<List<SubjectCount>> skills(String kind, String subject) async => listOf(
      (await h.getCached('/v1/esslce/skills', {'kind': kind, 'subject': subject}) as Json)['skills'],
      (j) => SubjectCount(j['skill'] as String, (j['questions'] as num).toInt()));
  Future<EsslceProgress> progress(String kind, String subject) async =>
      EsslceProgress(await h.get('/v1/esslce/progress', {'kind': kind, 'subject': subject}) as Json);
  Future<List<EsslceMistake>> mistakes(String kind, String subject, {int count = 20}) async =>
      listOf(await h.get('/v1/esslce/mistakes', {'kind': kind, 'subject': subject, 'count': count}), EsslceMistake.new);
  Future<List<EsslceQuestion>> diagnostic(String kind, String subject, {int count = 15, String? stream}) async => listOf(
      (await h.post('/v1/esslce/diagnostic', {'kind': kind, 'subject': subject, 'count': count, 'stream': ?stream}) as Json)['questions'],
      EsslceQuestion.new);
  Future<List<EsslceQuestion>> next(String kind, Json args) async =>
      listOf((await h.post('/v1/esslce/next', {'kind': kind, ...args}) as Json)['questions'], EsslceQuestion.new);
  Future<EsslceAnswer> answer(int questionId, int chosen, String mode) async =>
      EsslceAnswer(await h.post('/v1/esslce/answer', {'question_id': questionId, 'chosen_index': chosen, 'mode': mode}) as Json);
  Future<WrongChoiceNote?> whyWrong(int questionId, int chosen) async =>
      WrongChoiceNote.maybe(await h.post('/v1/esslce/why-wrong', {'question_id': questionId, 'chosen_index': chosen}));
  Future<Elaboration> elaborate(int questionId) async => Elaboration(await h.post('/v1/esslce/elaborate', {'question_id': questionId}) as Json);
  Future<Json> ask(int questionId, String message, List<Json> history) async =>
      await h.post('/v1/esslce/ask', {'question_id': questionId, 'message': message, 'history': history}) as Json;
  Future<Json> reviewCount() async => await h.get('/v1/esslce/review-count') as Json;
  Future<ExamSummary> examSummary(int paperId) async => ExamSummary(await h.post('/v1/esslce/exam-summary', {'paper_id': paperId}) as Json);
}

class PracticeApi {
  PracticeApi(this.h);
  final ApiClient h;
  Future<List<SubjectCount>> subjects(int grade) async =>
      listOf((await h.getCached('/v1/practice/subjects', {'grade': grade}) as Json)['subjects'], SubjectCount.fromJson);
  Future<List<PracticeUnit>> units(int grade, String subject) async =>
      listOf((await h.get('/v1/practice/units', {'grade': grade, 'subject': subject}) as Json)['units'], PracticeUnit.new);
  Future<List<PracticeQuestion>> next(int grade, String subject, {int count = 5, List<String>? units}) async => listOf(
      (await h.post('/v1/practice/next', {'grade': grade, 'subject': subject, 'count': count, 'units': ?units}) as Json)['questions'],
      PracticeQuestion.fromJson);
  Future<PracticeAnswer> answer(String questionId, int chosen) async =>
      PracticeAnswer(await h.post('/v1/practice/answer', {'question_id': questionId, 'chosen_index': chosen}) as Json);
  Future<WrongChoiceNote?> whyWrong(String questionId, int chosen) async =>
      WrongChoiceNote.maybe(await h.post('/v1/practice/why-wrong', {'question_id': questionId, 'chosen_index': chosen}));
  Future<PracticeProgress> progress(int grade, String subject) async =>
      PracticeProgress(await h.get('/v1/practice/progress', {'grade': grade, 'subject': subject}) as Json);
  Future<List<PracticeMistake>> mistakes(int grade, String subject) async =>
      listOf(await h.get('/v1/practice/mistakes', {'grade': grade, 'subject': subject, 'count': 20}), PracticeMistake.new);
  Future<void> report(String questionId, String reason) => h.post('/v1/practice/report', {'question_id': questionId, 'reason': reason});
}

class ProgressApi {
  ProgressApi(this.h);
  final ApiClient h;
  Future<int> streak() async => ((await h.get('/v1/progress/streak') as Json)['streak_days'] as num? ?? 0).toInt();
  Future<Readiness> readiness() async => Readiness.fromJson(await h.get('/v1/progress/readiness') as Json);
}

class NotesApi {
  NotesApi(this.h);
  final ApiClient h;
  Future<List<String>> subjects(int grade) async => strings((await h.getCached('/v1/notes/subjects', {'grade': grade}) as Json)['subjects']);
  Future<List<String>> units(int grade, String subject) async =>
      strings((await h.getCached('/v1/notes/units', {'grade': grade, 'subject': subject}) as Json)['units']);
  Future<StudyNote> note(int grade, String subject, String unit, void Function(String) onStage) async =>
      StudyNote(await streamGet(h, '/v1/notes/note', {'grade': grade, 'subject': subject, 'unit': unit}, onStage));
}

class StudyPlanApi {
  StudyPlanApi(this.h);
  final ApiClient h;
  Future<StudyPlan> week() async => StudyPlan(await h.get('/v1/study-plan/week') as Json);
  Future<StudyPlan> markDone(int day, int task, bool done) async =>
      StudyPlan(await h.post('/v1/study-plan/week/days/$day/tasks/$task/done?done=$done') as Json);
}

class PaymentsApi {
  PaymentsApi(this.h);
  final ApiClient h;
  Future<Entitlement> entitlement() async => Entitlement(await h.get('/v1/me/entitlement') as Json);
  Future<Json> submitReceipt(String transactionId, List<int> bytes, String filename) async => await h.multipart(
      '/v1/payments/submit-receipt', {'plan': 'yearly', 'transaction_id': transactionId}, 'receipt', bytes, filename) as Json;
  Future<ReferralSummary> referrals() async => ReferralSummary(await h.get('/v1/referrals/payouts') as Json);
  Future<ReferralSummary> requestPayout(String method, String account, String name) async => ReferralSummary(
      await h.post('/v1/referrals/payouts', {'method': method, 'account_number': account, 'account_name': name}) as Json);
}

class LeaderboardApi {
  LeaderboardApi(this.h);
  final ApiClient h;
  Future<Json?> latest() async => await h.get('/v1/mass-challenge/latest') as Json?;
  Future<List<LeaderRow>> weekly() async => listOf((await h.get('/v1/mass-challenge/weekly-leaderboard') as Json)['entries'], LeaderRow.new);
  Future<List<LeaderRow>> consistency() async =>
      listOf((await h.get('/v1/mass-challenge/consistency-leaderboard') as Json)['entries'], LeaderRow.new);
  Future<Json> challenge(int id) async => await h.get('/v1/mass-challenge/$id/leaderboard') as Json;
}
