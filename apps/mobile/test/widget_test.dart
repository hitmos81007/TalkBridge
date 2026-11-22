import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/app/talkbridge_app.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('TalkBridge App Shell Navigation & Screen Widget Tests (Hour 9)', () {
    late FakePermissionService fakePermissionService;

    setUp(() {
      fakePermissionService = FakePermissionService(
        microphoneStatus: AppPermissionStatus.denied,
        notificationStatus: AppPermissionStatus.granted,
      );
    });

    testWidgets('TalkBridge launches root app and renders Call Home Screen by default',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        TalkBridgeApp(permissionService: fakePermissionService),
      );
      await tester.pumpAndSettle();

      // Verify branding and core labels
      expect(find.text('TalkBridge'), findsOneWidget);
      expect(find.textContaining('Speak your language'), findsOneWidget);
      expect(find.textContaining('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.textContaining('తెలుగు (Telugu)'), findsOneWidget);
      expect(find.text('Call with Translation'), findsOneWidget);

      // Verify bottom navigation bar has all 3 destinations
      expect(find.text('Call'), findsOneWidget);
      expect(find.text('History'), findsOneWidget);
      expect(find.text('Settings'), findsOneWidget);
    });

    testWidgets('Navigation to History screen works and displays honest empty state',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        TalkBridgeApp(permissionService: fakePermissionService),
      );
      await tester.pumpAndSettle();

      // Tap on History tab
      await tester.tap(find.text('History'));
      await tester.pumpAndSettle();

      // Verify History screen title and empty state headline
      expect(find.text('Call History'), findsOneWidget);
      expect(find.text('No conversations yet'), findsOneWidget);
      expect(find.textContaining('Completed TalkBridge calls'), findsOneWidget);
    });

    testWidgets('Navigation to Settings screen works and displays permissions and languages',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        TalkBridgeApp(permissionService: fakePermissionService),
      );
      await tester.pumpAndSettle();

      // Tap on Settings tab
      await tester.tap(find.text('Settings'));
      await tester.pumpAndSettle();

      // Verify Settings screen elements
      expect(find.widgetWithText(AppBar, 'Settings'), findsOneWidget);
      expect(find.text('LANGUAGE PREFERENCES'), findsOneWidget);
      expect(find.text('DEVICE PERMISSIONS'), findsOneWidget);
      expect(find.text('Microphone'), findsOneWidget);
      expect(find.text('Notifications'), findsOneWidget);
      expect(find.text('App System Settings'), findsOneWidget);
    });

    testWidgets('Navigation back to Call Home screen works seamlessly',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        TalkBridgeApp(permissionService: fakePermissionService),
      );
      await tester.pumpAndSettle();

      // Go to Settings then back to Call
      await tester.tap(find.text('Settings'));
      await tester.pumpAndSettle();
      expect(find.text('DEVICE PERMISSIONS'), findsOneWidget);

      await tester.tap(find.text('Call'));
      await tester.pumpAndSettle();
      expect(find.text('Call with Translation'), findsOneWidget);
    });

    testWidgets('Tapping Call action does NOT initiate fake call and shows honest explanation',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        TalkBridgeApp(permissionService: fakePermissionService),
      );
      await tester.pumpAndSettle();

      // Tap Call with Translation
      await tester.tap(find.text('Call with Translation'));
      await tester.pumpAndSettle();

      // Verify dialog appears stating telephony is not configured yet
      expect(find.text('Telephony Not Configured'), findsOneWidget);
      expect(find.textContaining('does not simulate fake telephone calls'), findsOneWidget);

      // Dismiss dialog
      await tester.tap(find.text('Understood'));
      await tester.pumpAndSettle();

      expect(find.text('Telephony Not Configured'), findsNothing);
    });
  });
}
