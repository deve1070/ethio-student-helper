import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'api/client.dart';
import 'api/esh_api.dart';
import 'router.dart';
import 'state/session.dart';
import 'ui/theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final session = Session(EshApi(ApiClient()), SecureTokenStore())..restore();
  runApp(EshApp(session: session));
}

class EshApp extends StatefulWidget {
  const EshApp({super.key, required this.session});
  final Session session;
  @override
  State<EshApp> createState() => _EshAppState();
}

class _EshAppState extends State<EshApp> {
  late final router = buildRouter(widget.session);

  @override
  Widget build(BuildContext context) => ChangeNotifierProvider.value(
        value: widget.session,
        child: MaterialApp.router(
          title: 'Ethiopian Student Helper',
          debugShowCheckedModeBanner: false,
          theme: eshTheme(),
          routerConfig: router,
        ),
      );
}
