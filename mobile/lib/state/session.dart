// The signed-in student: the bearer token (kept in the Android Keystore through flutter_secure_storage), the
// profile from /v1/auth/me and whether they have Premium. The router listens to this: no token -> login;
// onboarding not done -> onboarding.
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../api/client.dart';
import '../api/esh_api.dart';
import '../api/models.dart';

/// Small values the app keeps on the phone between runs: the token, the last profile, an unfinished exam.
abstract class LocalStore {
  Future<String?> read(String key);
  Future<void> write(String key, String? value);
}

class SecureLocalStore implements LocalStore {
  final _storage = const FlutterSecureStorage();
  @override
  Future<String?> read(String key) => _storage.read(key: key);
  @override
  Future<void> write(String key, String? value) => value == null ? _storage.delete(key: key) : _storage.write(key: key, value: value);
}

class Session extends ChangeNotifier {
  Session(this.api, this.store) {
    api.http.onUnauthorized = () => signOut();
    api.http.onPaymentRequired = () {
      if (premium == false) return;
      premium = false;
      notifyListeners();
    };
  }

  static const tokenKey = 'esh_token';
  static const profileKey = 'esh_profile';

  final EshApi api;
  final LocalStore store;
  Profile? profile;
  bool ready = false; // the stored token has been checked

  /// The profile is the copy saved on the phone, because the server could not be reached; it is refreshed when the
  /// app comes back to the front or the student pulls Home down to refresh.
  bool offline = false;

  /// Whether the student has Premium; null until the server has answered.
  bool? premium;

  /// Set when the student tapped Connect Telegram: the profile is read again when they come back to the app.
  bool awaitingTelegramLink = false;

  Future<PublicConfig>? _publicConfig;

  bool get signedIn => api.http.token != null && profile != null;
  int get grade => profile?.gradeLevel ?? 12;

  Future<void> restore() async {
    final token = await store.read(tokenKey);
    if (token != null) {
      api.http.token = token;
      try {
        await _setProfile(await api.auth.me());
        refreshPremium();
      } on ApiError {
        api.http.token = null;
        await store.write(tokenKey, null);
      } on OfflineError {
        // Keep the token: the student is signed in, just offline. The last saved profile keeps their grade and
        // subjects right; with none saved, the screens show their own connection errors.
        final saved = await store.read(profileKey);
        profile = saved == null ? Profile({'user_id': '', 'onboarding_completed': true}) : Profile(jsonDecode(saved) as Json);
        offline = true;
      }
    }
    ready = true;
    notifyListeners();
  }

  Future<void> signIn(TokenResponse t) async {
    api.http.token = t.accessToken;
    await store.write(tokenKey, t.accessToken);
    await _setProfile(await api.auth.me());
    notifyListeners();
    refreshPremium();
  }

  Future<void> refreshProfile() async {
    await _setProfile(await api.auth.me());
    notifyListeners();
  }

  /// Called when the app comes back to the front: an offline profile, or a Telegram link the student just made in
  /// the bot, is read again. Failures are quiet; the screens show their own errors.
  Future<void> onResume() async {
    if (!signedIn || !(offline || awaitingTelegramLink)) return;
    try {
      await refreshProfile();
      if (premium == null) await refreshPremium();
      if (profile?.telegramLinked == true) awaitingTelegramLink = false;
    } catch (_) {}
  }

  /// Reads the plan again; returns it, or null when the server could not be reached.
  Future<Entitlement?> refreshPremium() async {
    try {
      final e = await api.payments.entitlement();
      premium = e.active;
      notifyListeners();
      return e;
    } catch (_) {
      return null;
    }
  }

  /// The public settings (Telegram channel, prices, payment accounts), loaded once per run.
  Future<PublicConfig> publicConfig() => _publicConfig ??= api.auth.publicConfig().catchError((Object e) {
        _publicConfig = null; // try again next time
        throw e;
      });

  void setProfile(Profile p) {
    _setProfile(p);
    notifyListeners();
  }

  Future<void> _setProfile(Profile p) async {
    profile = p;
    offline = false;
    await store.write(profileKey, jsonEncode(p.j));
  }

  Future<void> signOut() async {
    api.http.token = null;
    profile = null;
    premium = null;
    offline = false;
    await store.write(tokenKey, null);
    await store.write(profileKey, null);
    notifyListeners();
  }
}
