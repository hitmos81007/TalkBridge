import 'package:flutter/widgets.dart';
import '../controllers/preferences_controller.dart';

/// Inherited widget that propagates [PreferencesController] down the widget tree.
class PreferencesScope extends InheritedNotifier<PreferencesController> {
  const PreferencesScope({
    super.key,
    required PreferencesController controller,
    required super.child,
  }) : super(notifier: controller);

  /// Accesses the nearest [PreferencesController] and rebuilds on change.
  static PreferencesController of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<PreferencesScope>();
    assert(scope != null, 'No PreferencesScope found in widget tree.');
    return scope!.notifier!;
  }

  /// Accesses the nearest [PreferencesController] without registering for rebuilds.
  static PreferencesController maybeOf(BuildContext context) {
    final scope = context.getInheritedWidgetOfExactType<PreferencesScope>();
    return scope?.notifier ?? (throw StateError('No PreferencesScope found in context'));
  }
}
