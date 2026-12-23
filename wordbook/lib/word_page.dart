import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'backup.dart';
import 'shelf.dart';
import 'store.dart';
import 'transfer.dart';

class WordPage extends StatefulWidget {
  const WordPage({super.key, required this.store, required this.book});
  final Store store;
  final Entry book;
  @override
  State<WordPage> createState() => _WordPageState();
}

class _WordPageState extends State<WordPage> {
  final search = TextEditingController();
  final searchFocus = FocusNode();
  final entry = GlobalKey<_WordFormState>();
  String get id => widget.book['id'] as String;
  late Future<List<Entry>> list = widget.store.children(words, id);
  bool expandedSearch = false;

  void refresh() {
    if (mounted)
      setState(() {
        list = widget.store.children(words, id);
      });
  }

  @override
  void dispose() {
    search.dispose();
    searchFocus.dispose();
    super.dispose();
  }

  Future<void> save(Entry fields, [Entry? old]) async {
    final stamp = now();
    await widget.store.save(words, {
      if (old == null) ...{
        'id': uuid.v4(),
        'createdAt': stamp,
      } else ...{
        for (final key in ['id', 'createdAt']) key: old[key],
      },
      'wordbookId': id,
      ...fields,
      'updatedAt': stamp,
    });
    refresh();
  }

  Future<void> edit(Entry row) => showDialog<void>(
    context: context,
    builder: (context) => Dialog(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 620),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: WordForm(
            initial: row,
            onSave: (fields) async {
              await save(fields, row);
              if (context.mounted) Navigator.pop(context);
            },
          ),
        ),
      ),
    ),
  );

  Future<void> actions(Entry row, {Offset? at}) async {
    final overlay =
        Overlay.of(context).context.findRenderObject()! as RenderBox;
    final choice = await showMenu<String>(
      context: context,
      position: at == null
          ? RelativeRect.fromLTRB(
              overlay.size.width / 2,
              overlay.size.height / 3,
              overlay.size.width / 2,
              0,
            )
          : RelativeRect.fromSize(at & Size.zero, overlay.size),
      items: const [
        PopupMenuItem(value: 'move', child: Text('다른 단어장으로 옮기기')),
        PopupMenuItem(value: 'delete', child: Text('단어 삭제')),
      ],
    );
    if (!mounted) return;
    try {
      if (choice == 'move') {
        final result = await chooseDestination(
          context,
          widget.store,
          books,
          current: id,
        );
        if (result == null || !mounted) return;
        await widget.store.save(words, {
          ...row,
          'wordbookId': result.id,
          'updatedAt': now(),
        });
        refresh();
      } else if (choice == 'delete' &&
          await confirmDelete(
            context,
            row['term'] as String,
            '이 단어와 연결된 학습 기록을 삭제해요.',
          )) {
        await widget.store.remove(words, row['id'] as String);
        refresh();
      }
    } catch (_) {
      if (mounted) notice(context, '변경하지 못했어요. 다시 시도해 주세요.');
    }
  }

  void find() {
    setState(() => expandedSearch = true);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) searchFocus.requestFocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return CallbackShortcuts(
      bindings: {
        const SingleActivator(LogicalKeyboardKey.keyN, control: true): () =>
            entry.currentState?.termFocus.requestFocus(),
        const SingleActivator(LogicalKeyboardKey.keyF, control: true): find,
      },
      child: Focus(
        autofocus: true,
        child: Scaffold(
          appBar: AppBar(
            title: Text(widget.book['name'] as String),
            actions: [
              IconButton(
                onPressed: find,
                tooltip: '단어와 뜻 검색',
                icon: const Icon(Icons.search),
              ),
              IconButton(
                onPressed: () =>
                    exportBackup(context, widget.store, bookId: id),
                tooltip: '단어장 JSON 내보내기',
                icon: const Icon(Icons.file_upload_outlined),
              ),
              const SizedBox(width: 8),
            ],
          ),
          body: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 920),
              child: LayoutBuilder(
                builder: (context, constraints) => Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (expandedSearch)
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                        child: TextField(
                          controller: search,
                          focusNode: searchFocus,
                          onChanged: (_) => setState(() {}),
                          decoration: InputDecoration(
                            labelText: '단어 또는 뜻',
                            prefixIcon: const Icon(Icons.search),
                            suffixIcon: IconButton(
                              tooltip: '검색 닫기',
                              icon: const Icon(Icons.close),
                              onPressed: () => setState(() {
                                search.clear();
                                expandedSearch = false;
                              }),
                            ),
                          ),
                        ),
                      ),
                    Expanded(
                      child: FutureBuilder(
                        future: list,
                        builder: (context, state) {
                          if (state.hasError)
                            return Center(
                              child: TextButton(
                                onPressed: refresh,
                                child: const Text('목록을 다시 불러오기'),
                              ),
                            );
                          if (!state.hasData)
                            return const Center(
                              child: CircularProgressIndicator(),
                            );
                          final items = state.requireData;
                          final query = search.text.trim().toLowerCase();
                          final visible = query.isEmpty
                              ? items
                              : items
                                    .where(
                                      (row) =>
                                          [
                                            row['term'],
                                            ...(row['meanings'] as List),
                                          ].any(
                                            (text) => (text as String)
                                                .toLowerCase()
                                                .contains(query),
                                          ),
                                    )
                                    .toList();
                          if (visible.isEmpty)
                            return Padding(
                              padding: const EdgeInsets.fromLTRB(22, 22, 22, 0),
                              child: Align(
                                alignment: Alignment.topLeft,
                                child: Text(
                                  query.isEmpty
                                      ? '아래 입력칸에 첫 단어와 뜻을 적어 보세요.'
                                      : '검색 결과가 없어요.',
                                  style: Theme.of(context).textTheme.bodyLarge,
                                ),
                              ),
                            );
                          return ListView.separated(
                            padding: const EdgeInsets.symmetric(horizontal: 12),
                            itemCount: visible.length,
                            separatorBuilder: (_, _) =>
                                const Divider(height: 1),
                            itemBuilder: (context, index) {
                              final row = visible[visible.length - 1 - index];
                              final meanings = row['meanings'] as List;
                              return GestureDetector(
                                onSecondaryTapUp: (event) =>
                                    actions(row, at: event.globalPosition),
                                child: ListTile(
                                  onTap: () => edit(row),
                                  onLongPress: () => actions(row),
                                  title: Text(
                                    row['term'] as String,
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  subtitle: Padding(
                                    padding: const EdgeInsets.only(top: 4),
                                    child: Text(
                                      meanings.length == 1
                                          ? meanings.single as String
                                          : [
                                              for (
                                                var i = 0;
                                                i < meanings.length;
                                                i++
                                              )
                                                '${i + 1}. ${meanings[i]}',
                                            ].join('\n'),
                                    ),
                                  ),
                                  trailing: IconButton(
                                    tooltip: '단어 메뉴',
                                    icon: const Icon(Icons.more_horiz),
                                    onPressed: () => actions(row),
                                  ),
                                ),
                              );
                            },
                          );
                        },
                      ),
                    ),
                    ConstrainedBox(
                      constraints: BoxConstraints(
                        maxHeight: constraints.maxHeight * .73,
                      ),
                      child: Material(
                        color: colors.surfaceContainer,
                        borderRadius: const BorderRadius.vertical(
                          top: Radius.circular(14),
                        ),
                        child: SafeArea(
                          top: false,
                          child: Padding(
                            padding: const EdgeInsets.fromLTRB(14, 12, 14, 10),
                            child: WordForm(key: entry, onSave: save),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class WordForm extends StatefulWidget {
  const WordForm({super.key, this.initial, required this.onSave});
  final Entry? initial;
  final Future<void> Function(Entry) onSave;
  @override
  State<WordForm> createState() => _WordFormState();
}

class _Meaning {
  _Meaning([String value = '']) : text = TextEditingController(text: value);
  final TextEditingController text;
  final focus = FocusNode();
  void dispose() {
    text.dispose();
    focus.dispose();
  }
}

class _WordFormState extends State<WordForm> {
  late final term = TextEditingController(
    text: widget.initial?['term'] as String?,
  );
  final termFocus = FocusNode();
  late final List<_Meaning> meanings = [
    for (final value in widget.initial?['meanings'] as List? ?? [''])
      _Meaning(value as String),
  ];
  late final memo = TextEditingController(
    text: widget.initial?['memo'] as String?,
  );
  late final example = TextEditingController(
    text: widget.initial?['example'] as String?,
  );
  late final tags = TextEditingController(
    text: (widget.initial?['tags'] as List?)?.join(', '),
  );
  bool more = false;
  bool saving = false;
  String? error;

  @override
  void dispose() {
    term.dispose();
    termFocus.dispose();
    memo.dispose();
    example.dispose();
    tags.dispose();
    for (final field in meanings) {
      field.dispose();
    }
    super.dispose();
  }

  Future<void> submit() async {
    if (saving) return;
    final controllers = [
      term,
      ...meanings.map((field) => field.text),
      memo,
      example,
      tags,
    ];
    final submitted = controllers.map((controller) => controller.text).toList();
    final termValue = term.text.trim();
    final values = meanings
        .map((field) => field.text.text.trim())
        .where((value) => value.isNotEmpty)
        .toList();
    if (termValue.isEmpty || values.isEmpty) {
      setState(() => error = '단어와 뜻을 하나 이상 입력해 주세요.');
      (termValue.isEmpty ? termFocus : meanings.first.focus).requestFocus();
      return;
    }
    setState(() {
      saving = true;
      error = null;
    });
    try {
      final labels = tags.text
          .split(',')
          .map((tag) => tag.trim())
          .where((tag) => tag.isNotEmpty)
          .toList();
      await widget.onSave({
        'term': termValue,
        'meanings': values,
        if (memo.text.trim().isNotEmpty) 'memo': memo.text.trim(),
        if (example.text.trim().isNotEmpty) 'example': example.text.trim(),
        if (labels.isNotEmpty) 'tags': labels,
      });
      if (!mounted || widget.initial != null) return;
      if (controllers.indexed.any((item) => item.$2.text != submitted[item.$1]))
        return;
      termFocus.requestFocus();
      term.clear();
      meanings.first.text.clear();
      memo.clear();
      example.clear();
      tags.clear();
      setState(() {
        for (final field in meanings.skip(1).toList()) {
          WidgetsBinding.instance.addPostFrameCallback((_) => field.dispose());
        }
        meanings.removeRange(1, meanings.length);
        more = false;
      });
    } catch (_) {
      if (mounted) setState(() => error = '저장하지 못했어요. 입력한 내용은 그대로 있어요.');
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  void addMeaning() {
    final field = _Meaning();
    setState(() => meanings.add(field));
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) field.focus.requestFocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final editing = widget.initial != null;
    Widget termField() => TextField(
      controller: term,
      focusNode: termFocus,
      autofocus: editing,
      decoration: const InputDecoration(labelText: '단어 *'),
      textInputAction: TextInputAction.next,
      onEditingComplete: () => meanings.first.focus.requestFocus(),
    );
    Widget meaningField(int i) {
      final field = meanings[i];
      return TextField(
        key: ObjectKey(field),
        controller: field.text,
        focusNode: field.focus,
        decoration: InputDecoration(
          labelText: i == 0 ? '뜻 *' : '뜻 ${i + 1}',
          suffixIcon: i == 0
              ? null
              : IconButton(
                  tooltip: '이 뜻 삭제',
                  onPressed: saving
                      ? null
                      : () {
                          setState(() => meanings.remove(field));
                          WidgetsBinding.instance.addPostFrameCallback(
                            (_) => field.dispose(),
                          );
                        },
                  icon: const Icon(Icons.close),
                ),
        ),
        textInputAction: TextInputAction.done,
        onEditingComplete: () {},
        onSubmitted: (_) => submit(),
      );
    }

    return SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (editing)
            Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: Text(
                '단어 수정',
                style: Theme.of(context).textTheme.titleLarge,
              ),
            ),
          LayoutBuilder(
            builder: (context, constraints) => constraints.maxWidth >= 480
                ? Row(
                    children: [
                      Expanded(child: termField()),
                      const SizedBox(width: 10),
                      Expanded(flex: 2, child: meaningField(0)),
                    ],
                  )
                : Column(
                    children: [
                      termField(),
                      const SizedBox(height: 8),
                      meaningField(0),
                    ],
                  ),
          ),
          for (var i = 1; i < meanings.length; i++)
            Padding(
              key: ObjectKey(meanings[i]),
              padding: const EdgeInsets.only(top: 8),
              child: meaningField(i),
            ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Semantics(
                liveRegion: true,
                child: Text(
                  error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            ),
          if (more)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Column(
                children: [
                  TextField(
                    controller: example,
                    decoration: const InputDecoration(labelText: '예문'),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: memo,
                    maxLines: 2,
                    decoration: const InputDecoration(labelText: '메모'),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: tags,
                    decoration: const InputDecoration(labelText: '태그 (쉼표로 구분)'),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 5),
          Wrap(
            alignment: WrapAlignment.end,
            spacing: 6,
            runSpacing: 2,
            children: [
              TextButton(
                onPressed: saving ? null : addMeaning,
                child: const Text('+ 뜻 추가'),
              ),
              TextButton(
                onPressed: saving ? null : () => setState(() => more = !more),
                child: Text(more ? '접기' : '더보기'),
              ),
              if (editing)
                TextButton(
                  onPressed: saving ? null : () => Navigator.pop(context),
                  child: const Text('취소'),
                ),
              FilledButton(
                onPressed: saving ? null : submit,
                child: Text(saving ? '저장 중' : '저장'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
