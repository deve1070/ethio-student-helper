// The signed-in student: the bearer token (kept in the Android Keystore through flutter_secure_storage) and the
// profile from /v1/auth/me. The router listens to this: no token -> login; onboarding not done -> onboarding.
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../api/client.dart';
import '../api/esh_api.dart';
import '../api/models.dart';

abstract class TokenStore {
  Future<String?> read();
  Future<void> write(String? token);
}

class SecureTokenStore implements TokenStore {
  static const _key = 'esh_token';
  final _storage = const FlutterSecureStorage();
  @override
  Future<String?> read() => _storage.read(key: _key);
  @override
  Future<void> write(String? token) => token == null ? _storage.delete(key: _key) : _storage.write(key: _key, value: token);
}

class Session extends ChangeNotifier {
  Session(this.api, this.store) {
    api.http.onUnauthorized = () => signOut();
  }

  final EshApi api;
  final TokenStore store;
  Profile? profile;
  bool ready = false; // the stored token has been checked

  bool get signedIn => api.http.token != null && profile != null;
  int get grade => profile?.gradeLevel ?? 12;

  Future<void> restore() async {
    final token = await store.read();
    if (token != null) {
      api.http.token = token;
      try {
        profile = await api.auth.me();
      } on ApiError {
        api.http.token = null;
        await store.write(null);
      } on OfflineError {
        // keep the token: the student is signed in, just offline; screens show their own connection error
        profile = Profile({'user_id': '', 'onboarding_completed': true});
      }
    }
    ready = true;
    notifyListeners();
  }

  Future<void> signIn(TokenResponse t) async {
    api.http.token = t.accessToken;
    await store.write(t.accessToken);
    profile = await api.auth.me();
    notifyListeners();
  }

  Future<void> refreshProfile() async {
    profile = await api.auth.me();
    notifyListeners();
  }

  void setProfile(Profile p) {
    profile = p;
    notifyListeners();
  }

  Future<void> signOut() async {
    api.http.token = null;
    profile = null;
    await store.write(null);
    notifyListeners();
  }
}
