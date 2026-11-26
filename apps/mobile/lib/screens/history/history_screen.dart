import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../db/transcript_database.dart';

/// Call History screen displaying locally stored conversation transcripts.
/// Follows Document 03 & 04. Strictly local-only; supports GDPR swipe-to-delete.
class HistoryScreen extends StatefulWidget {
  final TranscriptRepository? transcriptRepository;

  const HistoryScreen({
    super.key,
    this.transcriptRepository,
  });

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  List<CallTranscriptRecord> _records = const [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadRecords();
  }

  Future<void> _loadRecords() async {
    final repo = widget.transcriptRepository;
    if (repo == null) {
      if (mounted) {
        setState(() {
          _records = const [];
          _isLoading = false;
        });
      }
      return;
    }
    try {
      final items = await repo.listCallRecords();
      if (mounted) {
        setState(() {
          _records = items;
          _isLoading = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _records = const [];
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _deleteRecord(String callId) async {
    final repo = widget.transcriptRepository;
    if (repo == null) return;
    await repo.deleteCallRecord(callId);
    await _loadRecords();
  }

  Future<void> _clearAll() async {
    final repo = widget.transcriptRepository;
    if (repo == null) return;
    await repo.clearAll();
    await _loadRecords();
  }

  String _formatDuration(int seconds) {
    final m = (seconds ~/ 60).toString().padLeft(2, '0');
    final s = (seconds % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Call History'),
        actions: [
          if (widget.transcriptRepository != null)
            IconButton(
              icon: const Icon(Icons.refresh),
              tooltip: 'Refresh history',
              onPressed: _loadRecords,
            ),
          if (_records.isNotEmpty)
            IconButton(
              icon: const Icon(Icons.delete_sweep_outlined),
              tooltip: 'Clear all local transcripts',
              onPressed: _clearAll,
            ),
        ],
      ),
      body: SafeArea(
        child: _isLoading
            ? const Center(child: CircularProgressIndicator())
            : _records.isEmpty
                ? _buildEmptyState()
                : RefreshIndicator(
                    onRefresh: _loadRecords,
                    child: ListView.separated(
                      padding: const EdgeInsets.all(16),
                      itemCount: _records.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (context, index) {
                        final rec = _records[index];
                        return Dismissible(
                          key: ValueKey('history_${rec.callId}'),
                          direction: DismissDirection.endToStart,
                          background: Container(
                            alignment: Alignment.centerRight,
                            padding: const EdgeInsets.only(right: 20),
                            decoration: BoxDecoration(
                              color: AppColors.danger,
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: const Icon(Icons.delete_outline,
                                color: Colors.white),
                          ),
                          onDismissed: (_) => _deleteRecord(rec.callId),
                          child: Material(
                            color: AppColors.surface,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14),
                              side: const BorderSide(color: AppColors.border),
                            ),
                            clipBehavior: Clip.antiAlias,
                            child: ExpansionTile(
                              tilePadding: const EdgeInsets.symmetric(
                                horizontal: 16,
                                vertical: 6,
                              ),
                              leading: CircleAvatar(
                                backgroundColor:
                                    AppColors.primary.withValues(alpha: 0.15),
                                child: Icon(
                                  rec.direction == 'incoming'
                                      ? Icons.call_received
                                      : Icons.call_made,
                                  color: AppColors.primary,
                                  size: 18,
                                ),
                              ),
                              title: Text(
                                rec.counterpartLabel.isNotEmpty
                                    ? rec.counterpartLabel
                                    : 'TalkBridge Call',
                                style: const TextStyle(
                                  color: AppColors.textPrimary,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              subtitle: Text(
                                '${rec.myLanguage} <-> ${rec.otherLanguage} · ${_formatDuration(rec.durationSeconds)} · ${rec.entries.length} lines',
                                style: const TextStyle(
                                  color: AppColors.textMuted,
                                  fontSize: 12,
                                ),
                              ),
                              children: rec.entries.isEmpty
                                  ? [
                                      const Padding(
                                        padding: EdgeInsets.fromLTRB(
                                            16, 0, 16, 14),
                                        child: Text(
                                          'No translated utterances captured in this call.',
                                          style: TextStyle(
                                            color: AppColors.textMuted,
                                            fontSize: 12,
                                          ),
                                        ),
                                      ),
                                    ]
                                  : rec.entries.map((entry) {
                                      return ListTile(
                                        dense: true,
                                        title: Text(
                                          entry.translatedText,
                                          style: const TextStyle(
                                            color: AppColors.textPrimary,
                                            fontSize: 13,
                                          ),
                                        ),
                                        subtitle: Text(
                                          '${entry.isCallerSpeaking ? 'You' : 'Other'}: ${entry.sourceText}',
                                          style: const TextStyle(
                                            color: AppColors.textMuted,
                                            fontSize: 11,
                                          ),
                                        ),
                                      );
                                    }).toList(),
                            ),
                          ),
                        );
                      },
                    ),
                  ),
      ),
    );
  }

  Widget _buildEmptyState() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(
                color: AppColors.surface,
                shape: BoxShape.circle,
                border: Border.all(color: AppColors.border),
              ),
              child: const Icon(
                Icons.history,
                size: 32,
                color: AppColors.textMuted,
              ),
            ),
            const SizedBox(height: 20),
            const Text(
              'No conversations yet',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.bold,
                color: AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'Completed TalkBridge calls and locally stored transcripts will appear here.\n\nRaw call audio is never recorded, and full transcripts are kept strictly on your device.',
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 13,
                color: AppColors.textMuted,
                height: 1.5,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
