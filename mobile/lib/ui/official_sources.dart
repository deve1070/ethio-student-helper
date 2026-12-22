// The "not a government app" notice with links to the official exam sources. Google Play requires apps that show
// government information (the national exam papers) to link to the original source and say they are independent.
import 'package:flutter/material.dart';

import 'promo_buttons.dart' show openExternal;
import 'theme.dart';

const officialSources = [
  ('Educational Assessment and Examinations Service (EAES)', 'https://eaes.et'),
  ('Ministry of Education', 'https://moe.gov.et'),
];

class OfficialSourcesCard extends StatelessWidget {
  const OfficialSourcesCard({super.key});

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('Not a government app', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
            const SizedBox(height: 6),
            const Text(
              'Ethiopian Student Helper is an independent study app. It does not represent the government, the '
              'Ministry of Education or the EAES. The national exam papers come from the EAES. For official exam '
              'news, timetables and results, use the official websites:',
              style: TextStyle(color: muted, fontSize: 15),
            ),
            for (final (name, url) in officialSources)
              TextButton.icon(
                style: TextButton.styleFrom(padding: EdgeInsets.zero, alignment: Alignment.centerLeft, minimumSize: const Size(0, 44)),
                onPressed: () => openExternal(Uri.parse(url)),
                icon: const Icon(Icons.open_in_new, size: 18),
                label: Text('$name: ${url.replaceFirst('https://', '')}', style: const TextStyle(fontSize: 15)),
              ),
          ]),
        ),
      );
}
