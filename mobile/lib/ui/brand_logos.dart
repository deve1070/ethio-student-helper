// The real Telegram logo and the bot picture (assets/brand/). Every place that talks about Telegram shows the logo
// and every place that talks about the bot shows the bot picture, so a student who does not read the text still
// sees where a button goes.
import 'package:flutter/material.dart';

class TelegramLogo extends StatelessWidget {
  const TelegramLogo({super.key, this.size = 24});
  final double size;
  @override
  Widget build(BuildContext context) =>
      Image.asset('assets/brand/telegram.png', width: size, height: size, excludeFromSemantics: true);
}

class BotLogo extends StatelessWidget {
  const BotLogo({super.key, this.size = 24});
  final double size;
  @override
  Widget build(BuildContext context) =>
      Image.asset('assets/brand/telegram_bot.png', width: size, height: size, excludeFromSemantics: true);
}
