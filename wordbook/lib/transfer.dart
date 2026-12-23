import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import 'backup.dart';
import 'shelf.dart' show detail, notice;
import 'store.dart';

Future<void> exportBackup(
  BuildContext context,
  Store store, {
  String? folderId,
  String? bookId,
}) async {
  var include = true;
  final accepted = await showDialog<bool>(
    context: context,
    builder: (context) => StatefulBuilder(
      builder: (context, update) => AlertDialog(
        title: const Text('JSON 내보내기'),
        content: CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          value: include,
          onChanged: (value) => update(() => include = value!),
          title: const Text('학습 기록 포함'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('저장 위치 선택'),
          ),
        ],
      ),
    ),
  );
  if (accepted != true || !context.mounted) return;
  try {
    final snapshot = (await store.snapshot()).scope(
      folderId: folderId,
      bookId: bookId,
      includeRecords: include,
    );
    final kind = bookId != null
        ? '단어장'
        : folderId != null
        ? '폴더'
        : '전체';
    final stamp = DateTime.now()
        .toLocal()
        .toIso8601String()
        .split('.')
        .first
        .replaceAll(':', '-');
    final exported = await FilePicker.platform.saveFile(
      dialogTitle: '백업 저장 위치',
      fileName: '단어장_${kind}_$stamp.json',
      type: FileType.custom,
      allowedExtensions: const ['json'],
      bytes: Uint8List.fromList(utf8.encode(snapshot.encode())),
      lockParentWindow: true,
    );
    if (context.mounted && exported != null) notice(context, 'JSON 백업을 저장했어요.');
  } catch (_) {
    if (context.mounted) notice(context, '파일을 저장하지 못했어요. 저장 위치를 다시 확인해 주세요.');
  }
}

Future<bool> importBackup(
  BuildContext context,
  Store store, {
  String? filePath,
}) async {
  try {
    if (filePath == null) {
      final picked = await FilePicker.platform.pickFiles(
        dialogTitle: 'JSON 백업 선택',
        type: FileType.custom,
        allowedExtensions: const ['json'],
        lockParentWindow: true,
      );
      filePath = picked?.files.single.path;
    }
    if (filePath == null || !context.mounted) return false;
    final file = File(filePath);
    if (await file.length() > 64 * 1024 * 1024)
      throw const FormatException('64MB 이하 JSON 백업만 불러올 수 있어요.');
    final input = Snapshot.decode(await file.readAsString());
    final base = await store.snapshot();
    final preview = planImport(base, input, ImportMode.skip);
    if (!context.mounted) return false;
    final imported = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) =>
          _ImportDialog(store: store, input: input, preview: preview),
    );
    if (imported == true && context.mounted) notice(context, '백업을 불러왔어요.');
    return imported == true;
  } catch (error) {
    if (context.mounted)
      notice(context, detail(error, '백업을 읽지 못했어요. 파일을 다시 확인해 주세요.'));
    return false;
  }
}

class _ImportDialog extends StatefulWidget {
  const _ImportDialog({
    required this.store,
    required this.input,
    required this.preview,
  });
  final Store store;
  final Snapshot input;
  final ImportPlan preview;
  @override
  State<_ImportDialog> createState() => _ImportDialogState();
}

class _ImportDialogState extends State<_ImportDialog> {
  ImportMode mode = ImportMode.skip;
  bool protect = true;
  bool busy = false;
  String? error;
  static const labels = {
    ImportMode.skip: '건너뛰기',
    ImportMode.overwrite: '덮어쓰기',
    ImportMode.copy: '둘 다 유지 (복사본 추가)',
    ImportMode.merge: '병합 (뜻 목록 합치기)',
  };

  Future<void> restore() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await widget.store.restore(widget.input, mode, protectNewer: protect);
      if (mounted) Navigator.pop(context, true);
    } catch (cause) {
      if (mounted)
        setState(() {
          busy = false;
          error = detail(cause, '불러오지 못했어요. 기존 데이터는 변경되지 않았어요.');
        });
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !busy,
    child: AlertDialog(
      title: const Text('불러오기 미리보기'),
      scrollable: true,
      content: SizedBox(
        width: 360,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              '새 항목 ${widget.preview.added}개, 중복 ${widget.preview.duplicates}개',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            const Text('폴더·단어장·단어를 센 개수예요. 먼저 ID를 비교하고, 없으면 위치와 이름을 비교해요.'),
            if (widget.preview.duplicates > 0) ...[
              const SizedBox(height: 16),
              DropdownButtonFormField<ImportMode>(
                initialValue: mode,
                isExpanded: true,
                decoration: const InputDecoration(labelText: '중복 처리'),
                items: [
                  for (final item in labels.entries)
                    DropdownMenuItem(
                      value: item.key,
                      child: Text(item.value, overflow: TextOverflow.ellipsis),
                    ),
                ],
                onChanged: busy
                    ? null
                    : (value) => setState(() {
                        mode = value!;
                        error = null;
                      }),
              ),
              if (mode == ImportMode.overwrite)
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: protect,
                  onChanged: busy
                      ? null
                      : (value) => setState(() => protect = value!),
                  title: const Text('더 최신인 항목 유지'),
                ),
              if (mode == ImportMode.skip)
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text('같은 폴더와 단어장은 사용하되, 중복 단어는 그대로 둬요.'),
                ),
              if (mode == ImportMode.copy)
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text('폴더 경로는 공유하고 중복 단어장은 별도 복사본으로 만들어요.'),
                ),
            ],
            if (error != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Semantics(
                  liveRegion: true,
                  child: Text(
                    error!,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: busy ? null : () => Navigator.pop(context),
          child: const Text('취소'),
        ),
        FilledButton(
          onPressed: busy ? null : restore,
          child: Text(busy ? '불러오는 중' : '불러오기'),
        ),
      ],
    ),
  );
}

class SettingsPage extends StatefulWidget {
  const SettingsPage({
    super.key,
    required this.store,
    required this.prefs,
    required this.setPref,
  });
  final Store store;
  final Map<String, String> prefs;
  final Future<void> Function(String, String) setPref;
  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late String theme = widget.prefs['theme'] ?? 'system';
  late double scale = double.tryParse(widget.prefs['scale'] ?? '') ?? 1;
  bool busy = false;

  Future<void> pref(String key, String value) async {
    try {
      await widget.setPref(key, value);
    } catch (_) {
      if (mounted) notice(context, '설정을 저장하지 못했어요.');
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !busy,
    child: Scaffold(
      appBar: AppBar(title: const Text('설정과 백업')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 700),
          child: ListView(
            padding: const EdgeInsets.all(18),
            children: [
              Text('화면', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: theme,
                decoration: const InputDecoration(labelText: '테마'),
                items: const [
                  DropdownMenuItem(value: 'system', child: Text('시스템 따라가기')),
                  DropdownMenuItem(value: 'light', child: Text('라이트')),
                  DropdownMenuItem(value: 'dark', child: Text('다크')),
                ],
                onChanged: (value) {
                  if (value != null) {
                    setState(() => theme = value);
                    pref('theme', value);
                  }
                },
              ),
              const SizedBox(height: 16),
              Text('글자 크기 ${(scale * 100).round()}%'),
              Slider(
                value: scale.clamp(.85, 1.4).toDouble(),
                min: .85,
                max: 1.4,
                divisions: 11,
                semanticFormatterCallback: (value) =>
                    '${(value * 100).round()}%',
                onChanged: (value) => setState(() => scale = value),
                onChangeEnd: (value) => pref('scale', value.toString()),
              ),
              const Divider(height: 32),
              Text('백업과 기기 이동', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 8),
              Text(
                Platform.isWindows
                    ? '파일 선택 또는 홈 화면에 JSON 파일을 끌어다 놓아 불러올 수 있어요.'
                    : '파일에 저장한 뒤 다른 기기에서 같은 JSON을 불러오세요.',
              ),
              const SizedBox(height: 8),
              ListTile(
                leading: const Icon(Icons.file_upload_outlined),
                title: const Text('전체 JSON 백업'),
                onTap: busy
                    ? null
                    : () async {
                        setState(() => busy = true);
                        try {
                          await exportBackup(context, widget.store);
                        } finally {
                          if (mounted) setState(() => busy = false);
                        }
                      },
              ),
              ListTile(
                leading: const Icon(Icons.file_download_outlined),
                title: const Text('JSON 백업 불러오기'),
                onTap: busy
                    ? null
                    : () async {
                        setState(() => busy = true);
                        final done = await importBackup(context, widget.store);
                        if (!mounted) return;
                        setState(() => busy = false);
                        if (done) Navigator.pop(context, true);
                      },
              ),
              const Divider(height: 32),
              const Text('단어장은 이 기기에만 저장돼요. 기기를 바꾸거나 앱을 삭제하기 전에 백업해 주세요.'),
            ],
          ),
        ),
      ),
    ),
  );
}
