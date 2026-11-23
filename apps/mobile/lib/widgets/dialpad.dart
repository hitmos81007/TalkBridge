import 'package:flutter/material.dart';
import '../app/app_theme.dart';

/// Modular numeric dialpad for telephone number entry.
/// Adheres to Material 3 accessibility rules (>= 48dp touch targets)
/// and Document 04 design system.
class Dialpad extends StatelessWidget {
  final ValueChanged<String> onDigitPressed;
  final VoidCallback onBackspacePressed;
  final VoidCallback? onClearPressed;

  const Dialpad({
    super.key,
    required this.onDigitPressed,
    required this.onBackspacePressed,
    this.onClearPressed,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        _buildRow(['1', '2', '3'], ['', 'ABC', 'DEF']),
        const SizedBox(height: 10),
        _buildRow(['4', '5', '6'], ['GHI', 'JKL', 'MNO']),
        const SizedBox(height: 10),
        _buildRow(['7', '8', '9'], ['PQRS', 'TUV', 'WXYZ']),
        const SizedBox(height: 10),
        _buildBottomRow(),
      ],
    );
  }

  Widget _buildRow(List<String> digits, List<String> subLabels) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceEvenly,
      children: List.generate(3, (index) {
        return _DialpadButton(
          digit: digits[index],
          subLabel: subLabels[index],
          onPressed: () => onDigitPressed(digits[index]),
        );
      }),
    );
  }

  Widget _buildBottomRow() {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceEvenly,
      children: [
        // Plus symbol helper button (for international format prefix)
        _DialpadActionButton(
          icon: Icons.add,
          tooltip: 'Add plus (+)',
          onPressed: () => onDigitPressed('+'),
        ),
        // 0 with '+' sub-label
        _DialpadButton(
          digit: '0',
          subLabel: '+',
          onPressed: () => onDigitPressed('0'),
        ),
        // Backspace with long-press to clear
        _DialpadActionButton(
          icon: Icons.backspace_outlined,
          tooltip: 'Backspace',
          onPressed: onBackspacePressed,
          onLongPress: onClearPressed,
        ),
      ],
    );
  }
}

class _DialpadButton extends StatelessWidget {
  final String digit;
  final String subLabel;
  final VoidCallback onPressed;

  const _DialpadButton({
    required this.digit,
    required this.subLabel,
    required this.onPressed,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 64,
      height: 60,
      child: Material(
        color: AppColors.raisedSurface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border, width: 1),
        ),
        child: InkWell(
          onTap: onPressed,
          borderRadius: BorderRadius.circular(16),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                digit,
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.bold,
                  color: AppColors.textPrimary,
                  height: 1.1,
                ),
              ),
              if (subLabel.isNotEmpty)
                Text(
                  subLabel,
                  style: const TextStyle(
                    fontSize: 9,
                    fontWeight: FontWeight.w600,
                    letterSpacing: 1.1,
                    color: AppColors.textMuted,
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _DialpadActionButton extends StatelessWidget {
  final IconData icon;
  final String tooltip;
  final VoidCallback onPressed;
  final VoidCallback? onLongPress;

  const _DialpadActionButton({
    required this.icon,
    required this.tooltip,
    required this.onPressed,
    this.onLongPress,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 64,
      height: 60,
      child: Material(
        color: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border, width: 1),
        ),
        child: InkWell(
          onTap: onPressed,
          onLongPress: onLongPress,
          borderRadius: BorderRadius.circular(16),
          child: Tooltip(
            message: tooltip,
            child: Center(
              child: Icon(
                icon,
                color: AppColors.textMuted,
                size: 22,
              ),
            ),
          ),
        ),
      ),
    );
  }
}
