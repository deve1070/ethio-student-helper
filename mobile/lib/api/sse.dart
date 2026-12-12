// Reads the backend's Server-Sent Events streams (api/routes_explain.py, api/routes_notes.py), the Dart twin of
// frontend/src/lib/sse.ts. Every event is one JSON object; every event but the last carries a student-facing
// "stage" label, and the last carries "done": true with the result fields or an "error" message (the HTTP status is
// already 200 by the time a mid-pipeline failure can happen, so the failure travels in that event).
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'client.dart';

class StreamError implements Exception {
  StreamError(this.message);
  final String message;

  @override
  String toString() => message;
}

Future<Map<String, dynamic>> readEvents(http.StreamedResponse res, void Function(String stage) onStage) async {
  Map<String, dynamic>? last;
  var buffer = '';
  await for (final chunk in res.stream.transform(utf8.decoder)) {
    buffer += chunk;
    final parts = buffer.split('\n\n');
    buffer = parts.removeLast();
    for (final part in parts) {
      final line = part.split('\n').where((l) => l.startsWith('data: ')).firstOrNull;
      if (line == null) continue;
      final event = jsonDecode(line.substring(6)) as Map<String, dynamic>;
      if (event['stage'] is String) onStage(event['stage'] as String);
      if (event['done'] == true) last = event;
    }
  }
  if (last == null) throw StreamError('The answer was interrupted. Please try again.');
  if (last['error'] is String) throw StreamError(last['error'] as String);
  return last;
}

Future<Map<String, dynamic>> streamGet(ApiClient api, String path, Map<String, Object?> params, void Function(String) onStage) async =>
    readEvents(await api.stream('GET', path, params: params), onStage);

Future<Map<String, dynamic>> streamPost(ApiClient api, String path, Object body, void Function(String) onStage) async =>
    readEvents(await api.stream('POST', path, body: body), onStage);
