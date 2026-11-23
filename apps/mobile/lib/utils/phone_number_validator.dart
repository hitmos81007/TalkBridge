/// Result of phone number validation and normalization.
class PhoneNumberValidationResult {
  final bool isValid;
  final String? rawInput;
  final String? nationalNumber;
  final String? normalizedE164;
  final String? formattedDisplay;
  final String? errorMessage;

  const PhoneNumberValidationResult.valid({
    required this.rawInput,
    required this.nationalNumber,
    required this.normalizedE164,
    required this.formattedDisplay,
  })  : isValid = true,
        errorMessage = null;

  const PhoneNumberValidationResult.invalid({
    required this.rawInput,
    required this.errorMessage,
  })  : isValid = false,
        nationalNumber = null,
        normalizedE164 = null,
        formattedDisplay = null;

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is PhoneNumberValidationResult &&
        other.isValid == isValid &&
        other.normalizedE164 == normalizedE164 &&
        other.errorMessage == errorMessage;
  }

  @override
  int get hashCode => Object.hash(isValid, normalizedE164, errorMessage);

  @override
  String toString() {
    if (isValid) {
      return 'PhoneNumberValidationResult.valid(e164: $normalizedE164, formatted: $formattedDisplay)';
    }
    return 'PhoneNumberValidationResult.invalid(error: $errorMessage)';
  }
}

/// Phone number validator and E.164 normalizer for TalkBridge.
/// Specifically configured for v1 Indian mobile numbering rules (+91).
class PhoneNumberValidator {
  static const String defaultCountryCode = '+91';
  static const String countryDigits = '91';
  static const int nationalMobileLength = 10;
  static const List<String> validMobilePrefixes = ['6', '7', '8', '9'];

  /// Normalizes a raw input string into canonical E.164 format (+91XXXXXXXXXX)
  /// if valid, or returns null if the input cannot be resolved to a valid Indian mobile number.
  static String? normalizeToE164(String? input) {
    final result = validate(input);
    return result.isValid ? result.normalizedE164 : null;
  }

  /// Validates raw user input against Indian mobile numbering rules and returns
  /// a structured [PhoneNumberValidationResult]. Never throws exceptions.
  static PhoneNumberValidationResult validate(String? input) {
    final raw = input ?? '';
    final trimmed = raw.trim();

    if (trimmed.isEmpty) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Please enter a mobile phone number.',
      );
    }

    // Reject special dialing characters (*, #), extensions, or non-phone symbols
    if (trimmed.contains('*') ||
        trimmed.contains('#') ||
        trimmed.toLowerCase().contains('ext') ||
        trimmed.toLowerCase().contains('x')) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Special codes, extensions, and symbols (*, #) are not supported.',
      );
    }

    // Check for unsupported letters
    final hasLetters = RegExp(r'[a-zA-Z]').hasMatch(trimmed);
    if (hasLetters) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Phone number must only contain digits.',
      );
    }

    // Reject duplicate plus signs or invalid plus positions
    if (trimmed.indexOf('+') > 0 || '+'.allMatches(trimmed).length > 1) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Invalid country code format.',
      );
    }

    // Clean whitespace and common visual formatting delimiters: space, hyphen, parens, dot
    String sanitized = trimmed.replaceAll(RegExp(r'[\s\-\(\)\.]'), '');
    bool hasCountryPrefix = false;

    // Check if input has an international prefix
    if (sanitized.startsWith('+')) {
      if (!sanitized.startsWith(defaultCountryCode)) {
        return PhoneNumberValidationResult.invalid(
          rawInput: raw,
          errorMessage: 'Only Indian phone numbers (+91) are currently supported.',
        );
      }
      hasCountryPrefix = true;
      // Strip leading '+91'
      sanitized = sanitized.substring(3);
    }

    // Only inspect leading 0 or un-prefixed 91 if +91 was not already stripped
    if (!hasCountryPrefix) {
      // Strip domestic Indian trunk prefix '0' (e.g., 09876543210 -> 9876543210)
      if (sanitized.startsWith('0') && sanitized.length == nationalMobileLength + 1) {
        sanitized = sanitized.substring(1);
      }
      // Strip un-prefixed country code '91' if total length is 12 (91 + 10 digits)
      else if (sanitized.startsWith(countryDigits) && sanitized.length == nationalMobileLength + 2) {
        sanitized = sanitized.substring(2);
      }
    }

    // Verify all remaining characters are digits
    if (!RegExp(r'^\d+$').hasMatch(sanitized)) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Phone number must contain only numeric digits.',
      );
    }

    // Validate length
    if (sanitized.length < nationalMobileLength) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Number is too short. Indian mobile numbers require 10 digits.',
      );
    }

    if (sanitized.length > nationalMobileLength) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Number is too long. Indian mobile numbers require exactly 10 digits.',
      );
    }

    // Validate Indian mobile starting digit: 6, 7, 8, 9
    final firstDigit = sanitized[0];
    if (!validMobilePrefixes.contains(firstDigit)) {
      return PhoneNumberValidationResult.invalid(
        rawInput: raw,
        errorMessage: 'Invalid mobile prefix. Indian mobile numbers must start with 6, 7, 8, or 9.',
      );
    }

    final nationalNumber = sanitized;
    final e164 = '$defaultCountryCode$nationalNumber';
    final formatted = formatForDisplay(nationalNumber);

    return PhoneNumberValidationResult.valid(
      rawInput: raw,
      nationalNumber: nationalNumber,
      normalizedE164: e164,
      formattedDisplay: formatted,
    );
  }

  /// Formats a 10-digit national number into standard Indian 5+5 display:
  /// `+91 98765 43210`
  static String formatForDisplay(String nationalNumber) {
    if (nationalNumber.length == 10) {
      final part1 = nationalNumber.substring(0, 5);
      final part2 = nationalNumber.substring(5, 10);
      return '$defaultCountryCode $part1 $part2';
    }
    return '$defaultCountryCode $nationalNumber';
  }
}
