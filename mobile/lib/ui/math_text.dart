// Text that may hold LaTeX, rendered with flutter_math_fork: the same five delimiter forms as the web's
// frontend/src/components/ui/MathText.tsx (an unwrapped \begin{aligned}, \[ \], \( \), $$ $$, $ $) and its **bold**.
// A formula on its own line (\[ \], $$ $$, aligned) gets its own tinted card; inline maths sits in the sentence.
// LaTeX the renderer cannot parse is shown as the raw text, never as a broken widget.
// A table printed with a question is stored one row per line ("| 1 | 0.5 | 10 |", or "Tuition fees | 120 | 60" in
// older records): two or more such lines in a row render as a table, the same rule as the web's splitTables.
import 'package:flutter/material.dart';
import 'package:flutter_math_fork/flutter_math.dart';

final _math = RegExp(
    r'\\begin\{(aligned|align)\}([\s\S]*?)\\end\{\1\}|\\\[([\s\S]*?)\\\]|\\\(([\s\S]*?)\\\)|\$\$([\s\S]*?)\$\$|\$([^$\n]*?)\$');
final _bold = RegExp(r'\*\*(.+?)\*\*');

bool _isRow(String line) {
  final t = line.trim();
  return t.startsWith('|') || t.split(' | ').length >= 3;
}

List<String> _cells(String line) {
  var t = line.trim();
  if (t.startsWith('|')) t = t.substring(1);
  if (t.endsWith('|')) t = t.substring(0, t.length - 1);
  return t.split('|').map((c) => c.trim()).toList();
}

/// The text split into plain-text parts (a String) and tables (a list of rows, each a list of cell texts).
List<Object> splitTables(String text) {
  final parts = <Object>[];
  var run = <String>[];
  void addText(String line) {
    if (parts.isNotEmpty && parts.last is String) {
      parts[parts.length - 1] = '${parts.last}\n$line';
    } else {
      parts.add(line);
    }
  }

  void flush() {
    if (run.length >= 2) {
      parts.add(run.map(_cells).toList());
    } else {
      run.forEach(addText);
    }
    run = <String>[];
  }

  for (final line in text.split('\n')) {
    if (_isRow(line)) {
      run.add(line);
    } else {
      flush();
      addText(line);
    }
  }
  flush();
  return parts;
}

class MathText extends StatelessWidget {
  const MathText(this.text, {super.key, this.style});
  final String text;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final base = style ?? DefaultTextStyle.of(context).style.copyWith(fontSize: 16, height: 1.45);
    final parts = splitTables(text);
    if (parts.length == 1 && parts.first is String) return _inline(parts.first as String, base);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      for (final p in parts)
        if (p is String)
          _inline(p, base)
        else
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Table(
                defaultColumnWidth: const IntrinsicColumnWidth(),
                border: TableBorder.all(color: const Color(0xFFE4E4E7)),
                children: [
                  for (final (i, row) in (p as List<List<String>>).indexed)
                    TableRow(
                      decoration: i == 0 ? const BoxDecoration(color: Color(0xFFF4F4F5)) : null,
                      children: [
                        for (final cell in row)
                          Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                            child: MathText(cell, style: base.copyWith(fontSize: (base.fontSize ?? 16) - 2)),
                          ),
                      ],
                    ),
                ],
              ),
            ),
          ),
    ]);
  }

  Widget _inline(String text, TextStyle base) {
    final blocks = <Widget>[];
    var spans = <InlineSpan>[];
    var last = 0;

    void flushSpans() {
      if (spans.isNotEmpty) {
        blocks.add(Text.rich(TextSpan(children: spans, style: base)));
        spans = <InlineSpan>[];
      }
    }

    for (final m in _math.allMatches(text)) {
      if (m.start > last) spans.addAll(_plain(text.substring(last, m.start)));
      final env = m.group(1);
      final display = env != null || m.group(3) != null || m.group(5) != null;
      final latex = env != null ? '\\begin{$env}${m.group(2)}\\end{$env}' : (m.group(3) ?? m.group(4) ?? m.group(5) ?? m.group(6) ?? '');
      if (display) {
        flushSpans();
        blocks.add(Container(
          width: double.infinity,
          margin: const EdgeInsets.symmetric(vertical: 6),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          decoration: BoxDecoration(color: const Color(0xFFEEF2FF), borderRadius: BorderRadius.circular(10)),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Math.tex(latex, mathStyle: MathStyle.display, textStyle: base,
                onErrorFallback: (_) => Text(latex, style: base)),
          ),
        ));
      } else {
        spans.add(WidgetSpan(
          alignment: PlaceholderAlignment.middle,
          child: Math.tex(latex, mathStyle: MathStyle.text, textStyle: base, onErrorFallback: (_) => Text(latex, style: base)),
        ));
      }
      last = m.end;
    }
    if (last < text.length) spans.addAll(_plain(text.substring(last)));
    flushSpans();
    if (blocks.length == 1) return blocks.first;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: blocks);
  }

  List<InlineSpan> _plain(String s) {
    final out = <InlineSpan>[];
    var last = 0;
    for (final m in _bold.allMatches(s)) {
      if (m.start > last) out.add(TextSpan(text: s.substring(last, m.start)));
      out.add(TextSpan(text: m.group(1), style: const TextStyle(fontWeight: FontWeight.w700)));
      last = m.end;
    }
    if (last < s.length) out.add(TextSpan(text: s.substring(last)));
    return out;
  }
}
