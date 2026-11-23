import 'package:flutter/widgets.dart';
import '../controllers/device_controller.dart';

/// InheritedNotifier providing [DeviceController] down the widget tree.
class DeviceScope extends InheritedNotifier<DeviceController> {
  const DeviceScope({
    super.key,
    required DeviceController controller,
    required super.child,
  }) : super(notifier: controller);

  /// Accesses the nearest [DeviceController] in the widget tree.
  static DeviceController of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<DeviceScope>();
    assert(scope != null, 'No DeviceScope found in the current BuildContext');
    return scope!.notifier!;
  }

  /// Reads [DeviceController] without registering for updates.
  static DeviceController? maybeOf(BuildContext context) {
    return context.dependOnInheritedWidgetOfExactType<DeviceScope>()?.notifier;
  }
}
