// HTTP client over the backend's /v1 contract (backend/api/routes_*.py), the Dart twin of
// frontend/src/lib/api.ts: bearer token, the backend's `detail` as the error message, and a 401 clears the
// session so the router sends the student to the login screen.
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

/// The production backend unless overridden at build time. Against a local backend from the Android emulator:
/// flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
const String apiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: 'https://api.esh.fidelhub.com');

/// The web app (settings.WEB_APP_URL on the backend); the privacy policy is its public /privacy page.
const String webBaseUrl = String.fromEnvironment('WEB_BASE_URL', defaultValue: 'https://esh.fidelhub.com');

class ApiError implements Exception {
  ApiError(this.status, this.message);
  final int status;
  final String message;

  @override
  String toString() => message;
}

/// Shown when the phone cannot reach the server at all (no data, airplane mode, server down).
class OfflineError implements Exception {
  @override
  String toString() => 'No connection. Check your internet and try again.';
}

String errorMessage(Object e) => e is ApiError || e is OfflineError ? e.toString() : 'Something went wrong. Please try again.';

/// The backend's FastAPI `detail`: a string, or a list of validation errors with a `msg` each.
String detailText(dynamic detail, String fallback) {
  if (detail is String && detail.isNotEmpty) return detail;
  if (detail is List && detail.isNotEmpty) {
    return detail.map((d) => d is Map && d['msg'] != null ? d['msg'].toString() : d.toString()).join('; ');
  }
  return fallback;
}

class ApiClient {
  ApiClient({http.Client? inner, this.onUnauthorized}) : _http = inner ?? http.Client();

  final http.Client _http;
  String? token;
  void Function()? onUnauthorized;

  Map<String, String> headers({bool json = false}) => {
        if (token != null) 'Authorization': 'Bearer $token',
        if (json) 'Content-Type': 'application/json',
      };

  Uri uri(String path, [Map<String, Object?>? params]) {
    final q = <String, String>{};
    params?.forEach((k, v) {
      if (v != null) q[k] = v.toString();
    });
    return Uri.parse('$apiBaseUrl$path').replace(queryParameters: q.isEmpty ? null : q);
  }

  Future<dynamic> get(String path, [Map<String, Object?>? params]) =>
      _send(() => _http.get(uri(path, params), headers: headers()));

  Future<dynamic> post(String path, [Object? body]) =>
      _send(() => _http.post(uri(path), headers: headers(json: true), body: body == null ? null : jsonEncode(body)));

  Future<dynamic> patch(String path, Object body) =>
      _send(() => _http.patch(uri(path), headers: headers(json: true), body: jsonEncode(body)));

  Future<dynamic> multipart(String path, Map<String, String> fields, String fileField, List<int> bytes, String filename) =>
      _send(() async {
        final req = http.MultipartRequest('POST', uri(path))
          ..headers.addAll(headers())
          ..fields.addAll(fields)
          ..files.add(http.MultipartFile.fromBytes(fileField, bytes, filename: filename));
        return http.Response.fromStream(await _http.send(req));
      });

  /// A streamed request (Server-Sent Events): the raw response for lib/api/sse.dart to read.
  Future<http.StreamedResponse> stream(String method, String path, {Map<String, Object?>? params, Object? body}) async {
    final req = http.Request(method, uri(path, params))..headers.addAll(headers(json: body != null));
    if (body != null) req.body = jsonEncode(body);
    late http.StreamedResponse res;
    try {
      res = await _http.send(req).timeout(const Duration(seconds: 30));
    } on Exception {
      throw OfflineError();
    }
    if (res.statusCode >= 400) {
      final text = await res.stream.bytesToString();
      _raise(res.statusCode, text, res.reasonPhrase);
    }
    return res;
  }

  Future<dynamic> _send(Future<http.Response> Function() call) async {
    late http.Response res;
    try {
      res = await call().timeout(const Duration(seconds: 90));
    } on TimeoutException {
      throw OfflineError();
    } on http.ClientException {
      throw OfflineError();
    } on Exception catch (e) {
      if (e.toString().contains('SocketException')) throw OfflineError();
      rethrow;
    }
    if (res.statusCode >= 400) _raise(res.statusCode, utf8.decode(res.bodyBytes), res.reasonPhrase);
    if (res.statusCode == 204 || res.bodyBytes.isEmpty) return null;
    return jsonDecode(utf8.decode(res.bodyBytes));
  }

  Never _raise(int status, String body, String? reason) {
    if (status == 401) onUnauthorized?.call();
    dynamic detail;
    try {
      detail = (jsonDecode(body) as Map)['detail'];
    } catch (_) {}
    throw ApiError(status, detailText(detail, reason ?? 'Request failed ($status)'));
  }
}
