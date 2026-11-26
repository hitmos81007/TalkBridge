import 'dart:convert';

/// Represents client device identity per Document 05 specifications.
/// Uses random installation IDs without hardware fingerprinting.
class DeviceIdentity {
  final String installationId;
  final String? deviceId;
  final String? assignedDid;
  final String? displayName;
  final String? inviteCode;
  final String? deviceToken;
  final DateTime? registeredAt;
  final DateTime? lastSeenAt;

  const DeviceIdentity({
    required this.installationId,
    this.deviceId,
    this.assignedDid,
    this.displayName,
    this.inviteCode,
    this.deviceToken,
    this.registeredAt,
    this.lastSeenAt,
  });

  /// Factory for a newly initialized, un-registered local identity.
  factory DeviceIdentity.initial(String installationId) {
    return DeviceIdentity(
      installationId: installationId,
    );
  }

  /// Whether the device has completed authoritative backend registration.
  bool get isRegistered => deviceId != null && deviceId!.isNotEmpty;

  /// User-friendly label for current registration status.
  String get statusLabel => isRegistered ? 'Registered' : 'Local Only (Unregistered)';

  DeviceIdentity copyWith({
    String? installationId,
    String? deviceId,
    String? assignedDid,
    String? displayName,
    String? inviteCode,
    String? deviceToken,
    DateTime? registeredAt,
    DateTime? lastSeenAt,
  }) {
    return DeviceIdentity(
      installationId: installationId ?? this.installationId,
      deviceId: deviceId ?? this.deviceId,
      assignedDid: assignedDid ?? this.assignedDid,
      displayName: displayName ?? this.displayName,
      inviteCode: inviteCode ?? this.inviteCode,
      deviceToken: deviceToken ?? this.deviceToken,
      registeredAt: registeredAt ?? this.registeredAt,
      lastSeenAt: lastSeenAt ?? this.lastSeenAt,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'installation_id': installationId,
      if (deviceId != null) 'device_id': deviceId,
      if (assignedDid != null) 'assigned_did': assignedDid,
      if (displayName != null) 'display_name': displayName,
      if (inviteCode != null) 'invite_code': inviteCode,
      if (deviceToken != null) 'device_token': deviceToken,
      if (registeredAt != null) 'registered_at': registeredAt!.toIso8601String(),
      if (lastSeenAt != null) 'last_seen_at': lastSeenAt!.toIso8601String(),
    };
  }

  String toJson() => jsonEncode(toMap());

  factory DeviceIdentity.fromMap(Map<String, dynamic> map) {
    return DeviceIdentity(
      installationId: map['installation_id'] as String,
      deviceId: map['device_id'] as String?,
      assignedDid: map['assigned_did'] as String?,
      displayName: map['display_name'] as String?,
      inviteCode: map['invite_code'] as String?,
      deviceToken: map['device_token'] as String?,
      registeredAt: map['registered_at'] != null
          ? DateTime.tryParse(map['registered_at'] as String)
          : null,
      lastSeenAt: map['last_seen_at'] != null
          ? DateTime.tryParse(map['last_seen_at'] as String)
          : null,
    );
  }

  factory DeviceIdentity.fromJson(String source) =>
      DeviceIdentity.fromMap(jsonDecode(source) as Map<String, dynamic>);

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is DeviceIdentity &&
        other.installationId == installationId &&
        other.deviceId == deviceId &&
        other.assignedDid == assignedDid &&
        other.displayName == displayName &&
        other.inviteCode == inviteCode &&
        other.deviceToken == deviceToken &&
        other.registeredAt == registeredAt;
  }

  @override
  int get hashCode => Object.hash(
        installationId,
        deviceId,
        assignedDid,
        displayName,
        inviteCode,
        deviceToken,
        registeredAt,
      );
}
