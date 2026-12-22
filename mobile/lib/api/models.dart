// Response shapes of the backend's /v1 routes, field for field as in frontend/src/lib/api.ts.
// ignore_for_file: sort_constructors_first

typedef Json = Map<String, dynamic>;

List<T> listOf<T>(dynamic v, T Function(Json) f) => (v as List? ?? const []).map((e) => f(e as Json)).toList();
List<String> strings(dynamic v) => (v as List? ?? const []).map((e) => e.toString()).toList();
List<int> ints(dynamic v) => (v as List? ?? const []).map((e) => (e as num).toInt()).toList();
double? dbl(dynamic v) => v == null ? null : (v as num).toDouble();
int? intOrNull(dynamic v) => v == null ? null : (v as num).toInt();

// ---------------------------------------------------------------- auth
class TokenResponse {
  TokenResponse(this.accessToken, this.userId);
  final String accessToken;
  final String userId;
  factory TokenResponse.fromJson(Json j) => TokenResponse(j['access_token'] as String, j['user_id'].toString());
}

/// /v1/auth/password-reset/request: status is code_sent, no_channel, email_busy or too_many; channels lists
/// where a sent code went ("email", "telegram").
class PasswordResetRequest {
  PasswordResetRequest(this.status, this.channels);
  final String status;
  final List<String> channels;
  factory PasswordResetRequest.fromJson(Json j) => PasswordResetRequest(j['status'] as String, strings(j['channels']));
}

class Profile {
  Profile(this.j);
  final Json j;
  String get userId => j['user_id'].toString();
  String? get fullName => j['full_name'] as String?;
  String? get email => j['email'] as String?;
  String? get phoneNumber => j['phone_number'] as String?;
  int? get gradeLevel => intOrNull(j['grade_level']);
  String? get stream => j['stream'] as String?;
  List<String> get subjectsSelected => strings(j['subjects_selected']);
  String? get examDate => j['exam_date'] as String?;
  int? get dailyGoalMinutes => intOrNull(j['daily_goal_minutes']);
  bool get onboardingCompleted => j['onboarding_completed'] == true;
  String get referralCode => (j['referral_code'] ?? '').toString();
  String get inviteLink => (j['invite_link'] ?? '').toString();
  String? get telegramChannelUrl => j['telegram_channel_url'] as String?;
  String? get telegramBotUrl => j['telegram_bot_url'] as String?;
  String? get privateGroupUrl => j['private_group_url'] as String?;
  bool get telegramLinked => j['telegram_linked'] == true;
  int? get schoolId => intOrNull(j['school_id']);
  String? get schoolName => j['school_name'] as String?;
  bool get nudgesOff => j['nudges_off'] == true;
  String get displayName => fullName?.trim().isNotEmpty == true ? fullName!.trim() : (phoneNumber ?? email ?? 'Student');
}

class StreamSubjects {
  StreamSubjects(this.naturalOnly, this.socialOnly, this.common);
  final List<String> naturalOnly, socialOnly, common;
  factory StreamSubjects.fromJson(Json j) =>
      StreamSubjects(strings(j['natural_only']), strings(j['social_only']), strings(j['common']));
  List<String> forStream(String? stream) =>
      [...common, ...(stream == 'social_science' ? socialOnly : stream == 'natural_science' ? naturalOnly : [...naturalOnly, ...socialOnly])];
}

class PublicConfig {
  PublicConfig(this.j);
  final Json j;
  String? get telegramChannelUrl => j['telegram_channel_url'] as String?;
  String? get telegramBotUrl => j['telegram_bot_url'] as String?;
  num get subscriptionPriceEtb => j['subscription_price_etb'] as num? ?? 0;
  num get referralRewardEtb => j['referral_reward_etb'] as num? ?? 0;
  String get telebirrNumber => (j['payment_telebirr_number'] ?? '').toString();
  String get cbeAccount => (j['payment_cbe_account'] ?? '').toString();
  String get accountName => (j['payment_account_name'] ?? '').toString();
}

class School {
  School(this.id, this.name);
  final int id;
  final String name;
  factory School.fromJson(Json j) => School((j['id'] as num).toInt(), j['name'] as String);
}

// ---------------------------------------------------------------- explain
class Citation {
  Citation(this.textbook, this.unit, this.page);
  final String textbook;
  final String? unit, page;
  factory Citation.fromJson(Json j) => Citation(j['textbook'].toString(), j['unit']?.toString(), j['page']?.toString());
  String get label => [textbook, if (unit != null && unit!.isNotEmpty) unit, if (page != null) 'p. $page'].join(' · ');
}

class ExplainResponse {
  ExplainResponse(this.answer, this.citations);
  final String answer;
  final List<Citation> citations;
  factory ExplainResponse.fromJson(Json j) => ExplainResponse(j['answer'] as String? ?? '', listOf(j['citations'], Citation.fromJson));
}

// ---------------------------------------------------------------- shared
class WrongChoiceNote {
  WrongChoiceNote(this.chosenIndex, this.tempting, this.wrong);
  final int chosenIndex;
  final String tempting, wrong;
  static WrongChoiceNote? maybe(dynamic j) => j == null
      ? null
      : WrongChoiceNote((j['chosen_index'] as num).toInt(), j['tempting'] as String? ?? '', j['wrong'] as String? ?? '');
}

class TrendPoint {
  TrendPoint(this.date, this.attempts, this.accuracy);
  final String date;
  final int attempts;
  final double? accuracy;
  factory TrendPoint.fromJson(Json j) => TrendPoint(j['date'] as String, (j['attempts'] as num).toInt(), dbl(j['accuracy']));
}

class SubjectCount {
  SubjectCount(this.subject, this.questions);
  final String subject;
  final int questions;
  factory SubjectCount.fromJson(Json j) => SubjectCount(j['subject'] as String, (j['questions'] as num? ?? 0).toInt());
}

// ---------------------------------------------------------------- practice (textbook questions)
class PracticeQuestion {
  PracticeQuestion(this.id, this.question, this.options, this.unit, this.difficulty);
  final String id, question, difficulty;
  final List<String> options;
  final String? unit;
  factory PracticeQuestion.fromJson(Json j) => PracticeQuestion(
      j['id'].toString(), j['question'] as String, strings(j['options']), j['unit'] as String?, (j['difficulty'] ?? '').toString());
}

class PracticeUnit {
  PracticeUnit(this.j);
  final Json j;
  String get unit => j['unit'] as String;
  int get questions => (j['questions'] as num).toInt();
  int get attempts => (j['attempts'] as num? ?? 0).toInt();
  double? get accuracy => dbl(j['accuracy']);
  String get level => (j['level'] ?? '').toString();
}

class PracticeAnswer {
  PracticeAnswer(this.j);
  final Json j;
  bool get isCorrect => j['is_correct'] == true;
  int get correctIndex => (j['correct_index'] as num).toInt();
  String get explanation => j['explanation'] as String? ?? '';
  String get supportingQuote => j['supporting_quote'] as String? ?? '';
  String get citation {
    final c = j['citation'] as Json? ?? const {};
    return [c['textbook'], c['unit'], if (c['page'] != null) 'p. ${c['page']}'].where((x) => x != null && '$x'.isNotEmpty).join(' · ');
  }

  WrongChoiceNote? get whyWrong => WrongChoiceNote.maybe(j['why_wrong']);
}

class PracticeMistake {
  PracticeMistake(this.j);
  final Json j;
  String get questionId => j['question_id'].toString();
  String get question => j['question'] as String;
  List<String> get options => strings(j['options']);
  int get chosenIndex => (j['chosen_index'] as num).toInt();
  int get correctIndex => (j['correct_index'] as num).toInt();
  String get explanation => j['explanation'] as String? ?? '';
  String? get unit => j['unit'] as String?;
  WrongChoiceNote? get whyWrong => WrongChoiceNote.maybe(j['why_wrong']);
}

class PracticeProgress {
  PracticeProgress(this.j);
  final Json j;
  int get attempts => (j['attempts'] as num? ?? 0).toInt();
  double? get accuracy => dbl(j['accuracy']);
  List<String> get weakestUnits => strings(j['weakest_units']);
  List<Json> get units => (j['units'] as List? ?? const []).cast<Json>();
  List<TrendPoint> get trend => listOf(j['trend'], TrendPoint.fromJson);
}

// ---------------------------------------------------------------- ESSLCE (national, pilot and model exams)
// National ESSLCE exams, model exams and pilot exams are separate sections of the app, never mixed
// (docs/dev_plans/exam_kind_sections.md). Map order is the order the sections are listed in.
const examSectionLabels = {'national': 'ESSLCE exams', 'model': 'Model exams', 'pilot': 'Pilot exams'};
const examSectionDescriptions = {
  'national': 'Real Grade 12 national exams from past years.',
  'model': 'Practice exams made by schools and education bureaus, in the national exam style.',
  'pilot': 'Trial exams given by the national exam office before the real exam.',
};

/// The route of a section page: the section's subject list, or a page of one subject in it.
String examPath(String kind, [String? subject, String rest = '']) =>
    '/exams/$kind${subject != null ? '/${Uri.encodeComponent(subject)}' : ''}$rest';

class EsslceQuestion {
  EsslceQuestion(this.j);
  final Json j;
  int get id => (j['id'] as num).toInt();
  int get itemNo => (j['item_no'] as num).toInt();
  String get paperTitle => j['paper_title'] as String? ?? '';
  String get examKind => j['exam_kind'] as String? ?? 'national';
  String? get section => j['section'] as String?;
  String get stem => j['stem'] as String? ?? '';
  List<String> get options => strings(j['options']);
  String? get passageText => j['passage_text'] as String?;
  String? get passageTitle => j['passage_title'] as String?;
  String? get unit => j['unit'] as String?;
  String? get skill => j['skill'] as String?;
  String? get diagramImageBase64 => j['diagram_image_base64'] as String?;
}

class EsslcePaper {
  EsslcePaper(this.j);
  final Json j;
  int get id => (j['id'] as num).toInt();
  String get title => j['title'] as String? ?? '';
  String get examKind => j['exam_kind'] as String? ?? 'national';
  int? get durationMinutes => intOrNull(j['duration_minutes']);
  int get readyForStudents => (j['ready_for_students'] as num? ?? 0).toInt();
}

class EsslceAnswer {
  EsslceAnswer(this.j);
  final Json j;
  bool get isCorrect => j['is_correct'] == true;
  List<int> get correctIndices => ints(j['correct_indices']);
  String? get answerNote => j['answer_note'] as String?;
  String? get explanation => j['explanation'] as String?;
  String? get supportingQuote => j['supporting_quote'] as String?;
  String? get explanationImageBase64 => j['explanation_image_base64'] as String?;
  WrongChoiceNote? get whyWrong => WrongChoiceNote.maybe(j['why_wrong']);
}

class EsslceCover {
  EsslceCover(this.j);
  final Json j;
  int get paperId => (j['paper_id'] as num).toInt();
  String get title => j['title'] as String? ?? '';
  int get itemCount => (j['item_count'] as num? ?? 0).toInt();
  List<String> get sections => strings(j['sections']);
}

class EsslceUnit {
  EsslceUnit(this.unit, this.grade, this.questions);
  final String unit;
  final int grade, questions;
  factory EsslceUnit.fromJson(Json j) =>
      EsslceUnit(j['unit'] as String, (j['grade'] as num).toInt(), (j['questions'] as num? ?? 0).toInt());
}

class EsslceProgress {
  EsslceProgress(this.j);
  final Json j;
  int get attempted => (j['attempted'] as num? ?? 0).toInt();
  int get correct => (j['correct'] as num? ?? 0).toInt();
  List<Json> get units => (j['units'] as List? ?? const []).cast<Json>();
  List<Json> get skills => (j['skills'] as List? ?? const []).cast<Json>();
  Json? get recommendation => j['recommendation'] as Json?;
  List<TrendPoint> get trend => listOf(j['trend'], TrendPoint.fromJson);
}

class EsslceMistake {
  EsslceMistake(this.j);
  final Json j;
  int get questionId => (j['question_id'] as num).toInt();
  int get itemNo => (j['item_no'] as num).toInt();
  String get paperTitle => j['paper_title'] as String? ?? '';
  String? get section => j['section'] as String?;
  String get stem => j['stem'] as String? ?? '';
  List<String> get options => strings(j['options']);
  String? get passageText => j['passage_text'] as String?;
  String? get passageTitle => j['passage_title'] as String?;
  int get chosenIndex => (j['chosen_index'] as num).toInt();
  List<int> get correctIndices => ints(j['correct_indices']);
  String? get answerNote => j['answer_note'] as String?;
  String? get explanation => j['explanation'] as String?;
  String? get explanationImageBase64 => j['explanation_image_base64'] as String?;
  String? get unit => j['unit'] as String?;
  WrongChoiceNote? get whyWrong => WrongChoiceNote.maybe(j['why_wrong']);
}

class ExamResult {
  ExamResult(this.j);
  final Json j;
  int get itemNo => (j['item_no'] as num).toInt();
  int get questionId => (j['question_id'] as num).toInt();
  int get chosenIndex => (j['chosen_index'] as num).toInt();
  bool get isCorrect => j['is_correct'] == true;
  List<int> get correctIndices => ints(j['correct_indices']);
  String? get answerNote => j['answer_note'] as String?;
}

class ExamSummary {
  ExamSummary(this.j);
  final Json j;
  int get attempted => (j['attempted'] as num? ?? 0).toInt();
  int get correct => (j['correct'] as num? ?? 0).toInt();
  int get totalEligible => (j['total_eligible'] as num? ?? 0).toInt();
  List<ExamResult> get results => listOf(j['results'], ExamResult.new);
}

class Elaboration {
  Elaboration(this.j);
  final Json j;
  String get content => j['content'] as String? ?? '';
  String? get contentImageBase64 => j['content_image_base64'] as String?;
  String? get citation {
    final c = j['citation'] as Json?;
    if (c == null) return null;
    final pages = c['page_start'] == null ? null : 'p. ${c['page_start']}${c['page_end'] != null && c['page_end'] != c['page_start'] ? '–${c['page_end']}' : ''}';
    return [c['textbook'], c['unit_or_chapter'], pages].where((x) => x != null && '$x'.isNotEmpty).join(' · ');
  }
}

// ---------------------------------------------------------------- progress, study plan, notes, leaderboard, payments
class SubjectReadiness {
  SubjectReadiness(this.subject, this.projected, this.coverage, this.answered);
  final String subject;
  final double? projected;
  final double coverage;
  final int answered;
  factory SubjectReadiness.fromJson(Json j) => SubjectReadiness(
      j['subject'] as String, dbl(j['projected']), dbl(j['coverage']) ?? 0, (j['answered'] as num? ?? 0).toInt());
}

class Readiness {
  Readiness(this.examDate, this.daysLeft, this.subjects);
  final String? examDate;
  final int? daysLeft;
  final List<SubjectReadiness> subjects;
  factory Readiness.fromJson(Json j) =>
      Readiness(j['exam_date'] as String?, intOrNull(j['days_left']), listOf(j['subjects'], SubjectReadiness.fromJson));
}

class StudyPlanTask {
  StudyPlanTask(this.j);
  final Json j;
  String get kind => j['kind'] as String? ?? '';
  String get label => j['label'] as String? ?? '';
  String? get subject => j['subject'] as String?;
  String? get unit => j['unit'] as String?;
  int? get minutes => intOrNull(j['minutes']);
  bool get done => j['done'] == true;
}

class StudyPlanDay {
  StudyPlanDay(this.j);
  final Json j;
  String get date => j['date'] as String? ?? '';
  String get rationale => j['rationale'] as String? ?? '';
  List<StudyPlanTask> get tasks => listOf(j['tasks'], StudyPlanTask.new);
}

class StudyPlan {
  StudyPlan(this.j);
  final Json j;
  int? get daysRemaining => intOrNull(j['days_remaining']);
  bool get realistic => j['realistic'] == true;
  int get shortfallMinutes => (j['shortfall_minutes'] as num? ?? 0).toInt();
  List<String> get missingSubjects => strings(j['missing_subjects']);
  String get weeklyNote => j['weekly_note'] as String? ?? '';
  List<StudyPlanDay> get days => listOf(j['days'], StudyPlanDay.new);
}

class StudyNoteSection {
  StudyNoteSection(this.j);
  final Json j;
  String get number => (j['number'] ?? '').toString();
  String get heading => j['heading'] as String? ?? '';
  String get summary => j['summary'] as String? ?? '';
  List<String> get examples => strings(j['examples']);
  String? get citation => Elaboration({'citation': j['citation']}).citation;
}

class StudyNote {
  StudyNote(this.j);
  final Json j;
  String get unit => j['unit'] as String? ?? '';
  String get overview => j['overview'] as String? ?? '';
  List<StudyNoteSection> get sections => listOf(j['sections'], StudyNoteSection.new);
}

class LeaderRow {
  LeaderRow(this.j);
  final Json j;
  String get name => j['display_name'] as String? ?? 'Student';
  int get correct => (j['correct'] as num? ?? 0).toInt();
  int get answered => (j['answered'] as num? ?? j['questions_answered'] as num? ?? 0).toInt();
  int get days => (j['days_participated'] as num? ?? 0).toInt();
}

class Entitlement {
  Entitlement(this.j);
  final Json j;
  bool get active => j['has_active_subscription'] == true;
  String? get expiresAt => j['subscription_expires_at'] as String?;
  int get used => (j['free_actions_used'] as num? ?? 0).toInt();
  int get quota => (j['free_actions_quota'] as num? ?? 0).toInt();
}

class ReferralSummary {
  ReferralSummary(this.j);
  final Json j;
  num get rewardPerReferral => j['reward_per_referral_etb'] as num? ?? 0;
  int get paidReferrals => (j['paid_referrals'] as num? ?? 0).toInt();
  num get earned => j['earned_etb'] as num? ?? 0;
  num get paid => j['paid_etb'] as num? ?? 0;
  num get pending => j['pending_etb'] as num? ?? 0;
  num get available => j['available_etb'] as num? ?? 0;
  List<Json> get requests => (j['requests'] as List? ?? const []).cast<Json>();
}
