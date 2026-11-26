import 'package:flutter/material.dart';
import 'app/talkbridge_app.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const TalkBridgeApp(enableForegroundPolling: true));
}
