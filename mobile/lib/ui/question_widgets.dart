// The pieces every question screen shares (ESSLCE, textbook practice, mistakes): the passage, the four options
// before and after answering, the printed-question note and "why did my choice look right".
import 'package:flutter/material.dart';

import '../api/models.dart';
import 'math_text.dart';
import 'theme.dart';
import 'widgets.dart';

const letters = ['A', 'B', 'C', 'D'];

/// The reading passage (or dialogue directions) a question is asked about; folded by default on a phone.
class PassageCard extends StatelessWidget {
  const PassageCard({super.key, required this.text, this.title});
  final String text;
  final String? title;

  @override
  Widget build(BuildContext context) => Card(
        color: const Color(0xFFFFFBEB),
        child: Theme(
          data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
          child: ExpansionTile(
            initiallyExpanded: true,
            leading: const Icon(Icons.menu_book_outlined, color: accent),
            title: Text(title?.isNotEmpty == true ? title! : 'Read the passage', style: const TextStyle(fontWeight: FontWeight.w600)),
            childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
            children: [MathText(text, style: const TextStyle(fontSize: 15, height: 1.55, color: ink))],
          ),
        ),
      );
}

class SectionNote extends StatelessWidget {
  const SectionNote(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(color: brandSoft, borderRadius: BorderRadius.circular(10)),
        child: MathText(text, style: const TextStyle(fontSize: 14, color: brandDark, height: 1.4)),
      );
}

/// Four options. Before answering they are buttons; after, the chosen one and the correct one(s) are coloured.
/// [correct] may be empty: a printed question with no correct option (its note says so).
class OptionList extends StatelessWidget {
  const OptionList({super.key, required this.options, this.chosen, this.correct, this.onChoose, this.selected});
  final List<String> options;
  final int? chosen; // the answered choice
  final List<int>? correct; // null until answered
  final int? selected; // exam mode: picked but not graded yet
  final void Function(int)? onChoose;

  @override
  Widget build(BuildContext context) {
    final answered = correct != null;
    return Column(
      children: [
        for (var i = 0; i < options.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: _option(i, answered),
          ),
      ],
    );
  }

  Widget _option(int i, bool answered) {
    final isCorrect = answered && correct!.contains(i);
    final isWrongPick = answered && chosen == i && !isCorrect;
    final isSelected = !answered && selected == i;
    final border = isCorrect ? good : isWrongPick ? bad : isSelected ? brand : const Color(0xFFE4E4E7);
    final fill = isCorrect ? const Color(0xFFF0FDF4) : isWrongPick ? const Color(0xFFFEF2F2) : isSelected ? brandSoft : Colors.white;
    return Material(
      color: fill,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: border, width: 1.4)),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: answered || onChoose == null ? null : () => onChoose!(i),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            CircleAvatar(
              radius: 13,
              backgroundColor: isCorrect ? good : isWrongPick ? bad : isSelected ? brand : const Color(0xFFF4F4F5),
              child: Text(letters[i],
                  style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: isCorrect || isWrongPick || isSelected ? Colors.white : ink)),
            ),
            const SizedBox(width: 12),
            Expanded(child: Padding(padding: const EdgeInsets.only(top: 2), child: MathText(options[i]))),
            if (isCorrect) const Icon(Icons.check_circle, color: good, size: 20),
            if (isWrongPick) const Icon(Icons.cancel, color: bad, size: 20),
          ]),
        ),
      ),
    );
  }
}

/// Said after answering a question that is faulty as printed: no option is correct, or several are.
class PrintedIssueNote extends StatelessWidget {
  const PrintedIssueNote(this.note, {super.key});
  final String note;
  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(color: const Color(0xFFFFFBEB), borderRadius: BorderRadius.circular(10)),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Icon(Icons.warning_amber_rounded, color: Color(0xFFB45309), size: 20),
          const SizedBox(width: 8),
          Expanded(child: MathText(note, style: const TextStyle(fontSize: 14, color: Color(0xFF78350F), height: 1.4))),
        ]),
      );
}

/// Why the picked option looked right and what is wrong with it. Uses [initial] when the backend sent it with the
/// answer; otherwise [load] runs straight away when [autoLoad] is set, or from a button.
class WhyWrongNote extends StatefulWidget {
  const WhyWrongNote({super.key, required this.chosenIndex, required this.load, this.initial, this.autoLoad = false});
  final int chosenIndex;
  final WrongChoiceNote? initial;
  final Future<WrongChoiceNote?> Function() load;
  final bool autoLoad;

  @override
  State<WhyWrongNote> createState() => _WhyWrongNoteState();
}

class _WhyWrongNoteState extends State<WhyWrongNote> {
  WrongChoiceNote? note;
  String state = 'idle';

  @override
  void initState() {
    super.initState();
    note = widget.initial;
    if (note == null && widget.autoLoad) _fetch();
  }

  Future<void> _fetch() async {
    setState(() => state = 'loading');
    try {
      final n = await widget.load();
      if (mounted) setState(() => (note = n, state = n == null ? 'error' : 'idle'));
    } catch (_) {
      if (mounted) setState(() => state = 'error');
    }
  }

  @override
  Widget build(BuildContext context) {
    final letter = letters[widget.chosenIndex.clamp(0, 3)];
    if (note != null) {
      return Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
            color: const Color(0xFFFFFBEB), borderRadius: BorderRadius.circular(10), border: Border.all(color: const Color(0xFFFDE68A))),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Why $letter looked right', style: const TextStyle(fontWeight: FontWeight.w700)),
          MathText(note!.tempting, style: const TextStyle(fontSize: 14, height: 1.4, color: ink)),
          const SizedBox(height: 8),
          const Text("Why it's wrong", style: TextStyle(fontWeight: FontWeight.w700)),
          MathText(note!.wrong, style: const TextStyle(fontSize: 14, height: 1.4, color: ink)),
        ]),
      );
    }
    if (state == 'loading') {
      return Row(children: [
        const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)),
        const SizedBox(width: 10),
        Text('Working out why $letter looked right…', style: const TextStyle(color: muted)),
      ]);
    }
    return Align(
      alignment: Alignment.centerLeft,
      child: TextButton.icon(
        onPressed: _fetch,
        icon: const Icon(Icons.help_outline),
        label: Text(state == 'error' ? "Couldn't load it. Try again" : 'Why did $letter look right?'),
      ),
    );
  }
}

/// The explanation after answering, with its textbook source.
class ExplanationCard extends StatelessWidget {
  const ExplanationCard({super.key, this.text, this.imageBase64, this.quote, this.source});
  final String? text, imageBase64, quote, source;

  @override
  Widget build(BuildContext context) {
    if ((text == null || text!.isEmpty) && imageBase64 == null) return const SizedBox.shrink();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Explanation', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
          const SizedBox(height: 6),
          if (text != null && text!.isNotEmpty) MathText(text!),
          if (imageBase64 != null) ...[const SizedBox(height: 8), PageImage(imageBase64!)],
          if (quote != null && quote!.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.only(left: 10),
              decoration: const BoxDecoration(border: Border(left: BorderSide(color: brand, width: 3))),
              child: MathText('“$quote”', style: const TextStyle(fontSize: 14, fontStyle: FontStyle.italic, color: muted, height: 1.4)),
            ),
          ],
          if (source != null && source!.isNotEmpty) ...[
            const SizedBox(height: 8),
            Row(children: [
              const Icon(Icons.menu_book, size: 15, color: muted),
              const SizedBox(width: 6),
              Expanded(child: Text(source!, style: const TextStyle(fontSize: 12.5, color: muted))),
            ]),
          ],
        ]),
      ),
    );
  }
}
