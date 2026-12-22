// Small shared pieces: loading/error states, section cards, subject names, base64 images.
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../api/client.dart';
import 'theme.dart';

const _subjectNames = {
  'scholastic_aptitude_test': 'SAT (Aptitude)',
  'mathematics': 'Mathematics',
  'information_technology': 'Information Technology',
};

String prettySubject(String s) =>
    _subjectNames[s] ?? s.split('_').map((w) => w.isEmpty ? w : '${w[0].toUpperCase()}${w.substring(1)}').join(' ');

String percent(double? x) => x == null ? '–' : '${(x * 100).round()}%';

/// A date from the server ("2027-06-15" or a full timestamp) written the way people read it ("Jun 15, 2027").
String readableDate(BuildContext context, String iso) {
  final d = DateTime.tryParse(iso);
  return d == null ? iso : MaterialLocalizations.of(context).formatMediumDate(d.toLocal());
}

/// Loads [future] and shows a spinner, an error with a retry button, or [builder]'s result.
class Loader<T> extends StatefulWidget {
  const Loader({super.key, required this.load, required this.builder});
  final Future<T> Function() load;
  final Widget Function(BuildContext, T, VoidCallback reload) builder;

  @override
  State<Loader<T>> createState() => _LoaderState<T>();
}

class _LoaderState<T> extends State<Loader<T>> {
  late Future<T> _future = widget.load();

  void _reload() => setState(() => _future = widget.load());

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
          if (snap.hasError) return ErrorState(errorMessage(snap.error!), onRetry: _reload);
          return widget.builder(context, snap.data as T, _reload);
        },
      );
}

class ErrorState extends StatelessWidget {
  const ErrorState(this.message, {super.key, this.onRetry});
  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.cloud_off, size: 40, color: muted),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center, style: const TextStyle(color: ink, fontSize: 15)),
            if (onRetry != null) ...[
              const SizedBox(height: 12),
              OutlinedButton(onPressed: onRetry, child: const Text('Try again')),
            ],
          ]),
        ),
      );
}

class EmptyState extends StatelessWidget {
  const EmptyState(this.title, {super.key, this.icon = Icons.inbox_outlined, this.subtitle});
  final String title;
  final String? subtitle;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 44, color: muted),
            const SizedBox(height: 12),
            Text(title, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
            if (subtitle != null) ...[
              const SizedBox(height: 6),
              Text(subtitle!, textAlign: TextAlign.center, style: const TextStyle(color: muted)),
            ],
          ]),
        ),
      );
}

class TapCard extends StatelessWidget {
  const TapCard({super.key, required this.child, this.onTap, this.padding = const EdgeInsets.all(16)});
  final Widget child;
  final VoidCallback? onTap;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) => Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(onTap: onTap, child: Padding(padding: padding, child: child)),
      );
}

class ListTileCard extends StatelessWidget {
  const ListTileCard({super.key, required this.title, this.subtitle, this.leading, this.trailing, this.onTap});
  final String title;
  final String? subtitle;
  final Widget? leading, trailing;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: TapCard(
          onTap: onTap,
          child: Row(children: [
            if (leading != null) ...[leading!, const SizedBox(width: 14)],
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                if (subtitle != null) ...[
                  const SizedBox(height: 3),
                  Text(subtitle!, style: const TextStyle(color: muted, fontSize: 14)),
                ],
              ]),
            ),
            trailing ?? (onTap != null ? const Icon(Icons.chevron_right, color: muted) : const SizedBox.shrink()),
          ]),
        ),
      );
}

class PageImage extends StatefulWidget {
  /// The real photographed page or a rendered formula, sent by the backend as base64. Pinch to zoom.
  const PageImage(this.base64, {super.key});
  final String base64;

  @override
  State<PageImage> createState() => _PageImageState();
}

class _PageImageState extends State<PageImage> {
  // Decoded once and kept: decoding again on every rebuild would also make Flutter decode the picture again, which
  // drains the battery of a cheap phone and makes scrolling stutter.
  late Uint8List bytes = base64Decode(widget.base64);

  @override
  void didUpdateWidget(PageImage old) {
    super.didUpdateWidget(old);
    if (old.base64 != widget.base64) bytes = base64Decode(widget.base64);
  }

  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(10),
        child: InteractiveViewer(maxScale: 4, child: Image.memory(bytes, fit: BoxFit.contain, gaplessPlayback: true)),
      );
}

/// A heading over a group of rows, in sentence case ("Study settings"): large and dark enough to read on a dim screen.
class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(2, 18, 2, 8),
        child: Text(text, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: ink)),
      );
}

void showSnack(BuildContext context, String message) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
