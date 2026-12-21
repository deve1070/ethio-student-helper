// Text that may hold LaTeX, rendered with flutter_math_fork: the same five delimiter forms as the web's
// frontend/src/components/ui/MathText.tsx (an unwrapped \begin{aligned}, \[ \], \( \), $$ $$, $ $) and its **bold** and *italic*.
// A formula on its own line (\[ \], $$ $$, aligned) gets its own tinted card; inline maths sits in the sentence.
// LaTeX the renderer cannot parse is shown as the raw text, never as a broken widget.
// A table printed with a question is stored one row per line ("| 1 | 0.5 | 10 |", or "Tuition fees | 120 | 60" in
// older records): two or more such lines in a row render as a table, the same rule as the web's splitTables.
import 'package:flutter/material.dart';
import 'package:flutter_math_fork/flutter_math.dart';

// The first alternative is an escaped character in the ordinary text, such as the "\_\_\_\_" of a printed blank: LaTeX
// needs the backslash, a reader must not see it. Inside a formula the formula alternative starts first. A stray backslash straight before "\(" is dropped too.
final _math = RegExp(
    r'\\([_%&#$]|(?=\\[(\[]))|\\begin\{(aligned|align)\}([\s\S]*?)\\end\{\2\}|\\\[([\s\S]*?)\\\]|\\\(([\s\S]*?)\\\)|\$\$([\s\S]*?)\$\$|\$([^$\n]*?)\$');
// **bold**, or *italic* when the star opens a word and closes one, so "2 * 3 * 4" stays as it is.
final _emphasis = RegExp(r'\*\*(.+?)\*\*|(^|[\s("“])\*([^*\s](?:[^*\n]*[^*\s])?)\*(?![\w*])');

/// The text without the backslash of an escaped character, for places that show a line of plain text.
String unescapeText(String text) => text.replaceAllMapped(RegExp(r'\\([_%&#$])'), (m) => m.group(1)!);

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
    var plain = ''; // ordinary text since the last formula, kept whole so a **bold** phrase with a blank in it stays one

    void flushPlain() {
      if (plain.isNotEmpty) spans.addAll(_plain(plain));
      plain = '';
    }

    void flushSpans() {
      if (spans.isNotEmpty) {
        blocks.add(Text.rich(TextSpan(children: spans, style: base)));
        spans = <InlineSpan>[];
      }
    }

    for (final m in _math.allMatches(text)) {
      plain += text.substring(last, m.start);
      last = m.end;
      if (m.group(1) != null) {
        plain += m.group(1)!;
        continue;
      }
      final env = m.group(2);
      final display = env != null || m.group(4) != null || m.group(6) != null;
      final latex = env != null ? '\\begin{$env}${m.group(3)}\\end{$env}' : (m.group(4) ?? m.group(5) ?? m.group(6) ?? m.group(7) ?? '');
      // a formula card is already on its own line; the line breaks around it would add empty lines
      if (display) {
        plain = plain.replaceFirst(RegExp(r'\n[ \t]*$'), '');
        last += RegExp(r'^[ \t]*\n?').firstMatch(text.substring(last))!.end;
      }
      flushPlain();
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
    }
    plain += text.substring(last);
    flushPlain();
    flushSpans();
    if (blocks.length == 1) return blocks.first;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: blocks);
  }

  List<InlineSpan> _plain(String raw) {
    // some explanations write emphasis as LaTeX outside any formula: "matches option \textbf{B}"
    final s = raw
        .replaceAllMapped(RegExp(r'\\textbf\{([^{}]*)\}'), (m) => '**${m.group(1)}**')
        .replaceAllMapped(RegExp(r'\\textit\{([^{}]*)\}'), (m) => '*${m.group(1)}*');
    final out = <InlineSpan>[];
    var last = 0;
    for (final m in _emphasis.allMatches(s)) {
      final before = s.substring(last, m.start) + (m.group(2) ?? '');
      if (before.isNotEmpty) out.add(TextSpan(text: before));
      out.add(m.group(1) != null
          ? TextSpan(text: m.group(1), style: const TextStyle(fontWeight: FontWeight.w700))
          : TextSpan(text: m.group(3), style: const TextStyle(fontStyle: FontStyle.italic)));
      last = m.end;
    }
    if (last < s.length) out.add(TextSpan(text: s.substring(last)));
    return out;
  }
}
