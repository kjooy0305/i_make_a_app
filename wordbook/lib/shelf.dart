import 'dart:io';

import 'package:desktop_drop/desktop_drop.dart';
import 'package:flutter/material.dart';

import 'backup.dart';
import 'transfer.dart';
import 'store.dart';
import 'word_page.dart';

Future<bool> confirmDelete(
  BuildContext context,
  String name,
  String details,
) async =>
    await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('‘$name’ 삭제'),
        content: Text('$details\n삭제한 항목은 되돌릴 수 없어요.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('취소'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('삭제'),
          ),
        ],
      ),
    ) ??
    false;

void notice(BuildContext context, String message) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

String detail(Object error, String fallback) =>
    error is FormatException ? error.message : fallback;

class Shelf extends StatefulWidget {
  const Shelf({
    super.key,
    required this.store,
    required this.prefs,
    required this.setPref,
  });
  final Store store;
  final Map<String, String> prefs;
  final Future<void> Function(String, String) setPref;

  @override
  State<Shelf> createState() => _ShelfState();
}

class _ShelfState extends State<Shelf> {
  Store get store => widget.store;
  String? folderId;
  late Future<
    ({List<Entry> path, List<Entry> folders, List<Entry> books, Entry? recent})
  >
  view = load();
  bool transferring = false;

  Future<
    ({List<Entry> path, List<Entry> folders, List<Entry> books, Entry? recent})
  >
  load() async {
    final selected = folderId;
    final trail = <Entry>[];
    String? next = selected;
    while (next != null) {
      final item = await store.get(folders, next);
      if (item == null) break;
      trail.add(item);
      next = item['parentId'] as String?;
    }
    final recentId = widget.prefs['recent'];
    return (
      path: trail.reversed.toList(),
      folders: await store.children(folders, selected),
      books: selected == null
          ? <Entry>[]
          : await store.children(books, selected),
      recent: selected == null && recentId != null
          ? await store.get(books, recentId)
          : null,
    );
  }

  void refresh() {
    if (mounted)
      setState(() {
        view = load();
      });
  }

  void go(String? id) => setState(() {
    folderId = id;
    view = load();
  });

  Future<void> openBook(Entry book) async {
    await widget.setPref('recent', book['id'] as String);
    if (!mounted) return;
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => WordPage(store: store, book: book),
      ),
    );
    refresh();
  }

  Future<void> nameItem(String table, [Entry? row]) async {
    final label = table == folders ? '폴더' : '단어장';
    final name = await showDialog<String>(
      context: context,
      builder: (_) =>
          NameDialog(label: label, initial: row?['name'] as String?),
    );
    if (name == null || !mounted) return;
    try {
      final stamp = now();
      await store.save(table, {
        if (row == null) ...{
          'id': uuid.v4(),
          table == folders ? 'parentId' : 'folderId': folderId,
          'createdAt': stamp,
        } else
          ...row,
        'name': name,
        'updatedAt': stamp,
      });
      refresh();
    } catch (_) {
      if (mounted) notice(context, '$label 이름을 저장하지 못했어요.');
    }
  }

  Future<void> move(String table, Entry row) async {
    final key = table == folders ? 'parentId' : 'folderId';
    final result = await chooseDestination(
      context,
      store,
      folders,
      current: row[key] as String?,
      exclude: table == folders ? row['id'] as String : null,
      allowHome: table == folders,
    );
    if (result == null || !mounted) return;
    try {
      await store.save(table, {...row, key: result.id, 'updatedAt': now()});
      refresh();
    } catch (error) {
      if (mounted) notice(context, detail(error, '항목을 옮기지 못했어요.'));
    }
  }

  Future<void> remove(String table, Entry row) async {
    final id = row['id'] as String;
    try {
      final counts = await store.countUnder(table, id);
      if (!mounted) return;
      final countsLabel = table == books
          ? '단어 ${counts.words}개'
          : '하위 폴더 ${counts.folders}개, 단어장 ${counts.books}개, 단어 ${counts.words}개';
      if (await confirmDelete(
        context,
        row['name'] as String,
        '$countsLabel도 함께 삭제돼요.',
      )) {
        await store.remove(table, id);
        refresh();
      }
    } catch (_) {
      if (mounted) notice(context, '삭제하지 못했어요. 다시 시도해 주세요.');
    }
  }

  Future<void> actions(String table, Entry row, {Offset? at}) async {
    final label = table == folders ? '폴더' : '단어장';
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
      items: [
        const PopupMenuItem(value: 'rename', child: Text('이름 바꾸기')),
        const PopupMenuItem(value: 'move', child: Text('옮기기')),
        const PopupMenuItem(value: 'export', child: Text('JSON 내보내기')),
        PopupMenuItem(value: 'delete', child: Text('$label 삭제')),
      ],
    );
    if (!mounted) return;
    switch (choice) {
      case 'rename':
        await nameItem(table, row);
      case 'move':
        await move(table, row);
      case 'export':
        await exportBackup(
          context,
          store,
          folderId: table == folders ? row['id'] as String : null,
          bookId: table == books ? row['id'] as String : null,
        );
      case 'delete':
        await remove(table, row);
    }
  }

  Future<void> receive(String? path) async {
    if (transferring || ModalRoute.of(context)?.isCurrent != true) return;
    transferring = true;
    try {
      if (await importBackup(context, store, filePath: path) && mounted)
        go(null);
    } finally {
      transferring = false;
    }
  }

  Widget tile(String table, Entry row) {
    final isFolder = table == folders;
    return GestureDetector(
      onSecondaryTapUp: (event) =>
          actions(table, row, at: event.globalPosition),
      child: ListTile(
        leading: Icon(
          isFolder ? Icons.folder_outlined : Icons.menu_book_outlined,
          color: Theme.of(context).colorScheme.primary,
        ),
        title: Text(row['name'] as String),
        subtitle: Text(isFolder ? '폴더' : '단어장'),
        onTap: () => isFolder ? go(row['id'] as String) : openBook(row),
        onLongPress: () => actions(table, row),
        trailing: IconButton(
          tooltip: '항목 메뉴',
          icon: const Icon(Icons.more_horiz),
          onPressed: () => actions(table, row),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final shelf = Scaffold(
      appBar: AppBar(
        title: const Text('나만의 단어장'),
        leading: folderId != null
            ? IconButton(
                tooltip: '위 폴더',
                icon: const Icon(Icons.arrow_back),
                onPressed: () async {
                  final row = await store.get(folders, folderId!);
                  if (mounted) go(row?['parentId'] as String?);
                },
              )
            : null,
        actions: [
          IconButton(
            tooltip: '설정과 백업',
            icon: const Icon(Icons.settings_outlined),
            onPressed: () async {
              final imported = await Navigator.of(context).push<bool>(
                MaterialPageRoute(
                  builder: (_) => SettingsPage(
                    store: store,
                    prefs: widget.prefs,
                    setPref: widget.setPref,
                  ),
                ),
              );
              if (imported == true && mounted)
                go(null);
              else
                refresh();
            },
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: FutureBuilder(
        future: view,
        builder: (context, snapshot) {
          if (snapshot.hasError)
            return Center(
              child: TextButton(
                onPressed: refresh,
                child: const Text('목록을 읽지 못했어요. 다시 불러오기'),
              ),
            );
          if (snapshot.connectionState != ConnectionState.done)
            return const Center(child: CircularProgressIndicator());
          final data = snapshot.requireData;
          return Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 920),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: [
                          TextButton(
                            onPressed: folderId == null ? null : () => go(null),
                            child: const Text('홈'),
                          ),
                          for (final item in data.path) ...[
                            const Icon(Icons.chevron_right, size: 17),
                            TextButton(
                              onPressed: item['id'] == folderId
                                  ? null
                                  : () => go(item['id'] as String),
                              child: Text(item['name'] as String),
                            ),
                          ],
                        ],
                      ),
                    ),
                    if (data.recent case final recent?)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: Material(
                          color: colors.secondaryContainer,
                          borderRadius: BorderRadius.circular(10),
                          child: ListTile(
                            leading: const Icon(Icons.history),
                            title: Text(recent['name'] as String),
                            subtitle: const Text('최근 단어장 이어서 열기'),
                            trailing: const Icon(Icons.arrow_forward),
                            onTap: () => openBook(recent),
                          ),
                        ),
                      ),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      alignment: WrapAlignment.end,
                      children: [
                        OutlinedButton.icon(
                          onPressed: () => nameItem(folders),
                          icon: const Icon(Icons.create_new_folder_outlined),
                          label: const Text('새 폴더'),
                        ),
                        if (folderId != null)
                          FilledButton.tonalIcon(
                            onPressed: () => nameItem(books),
                            icon: const Icon(Icons.add),
                            label: const Text('새 단어장'),
                          ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Expanded(
                      child: data.folders.isEmpty && data.books.isEmpty
                          ? Align(
                              alignment: Alignment.topLeft,
                              child: Padding(
                                padding: const EdgeInsets.symmetric(
                                  vertical: 28,
                                  horizontal: 8,
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Icon(
                                      Icons.collections_bookmark_outlined,
                                      size: 36,
                                      color: colors.primary,
                                    ),
                                    const SizedBox(height: 12),
                                    Text(
                                      folderId == null
                                          ? '공부한 것을 한곳에'
                                          : '아직 비어 있어요',
                                      style: Theme.of(context)
                                          .textTheme
                                          .headlineSmall
                                          ?.copyWith(
                                            fontWeight: FontWeight.w700,
                                          ),
                                    ),
                                    const SizedBox(height: 8),
                                    Text(
                                      folderId == null
                                          ? '첫 폴더를 만들고, 그 안에 단어장을 추가해 보세요.'
                                          : '여기에 하위 폴더나 단어장을 만들 수 있어요.',
                                    ),
                                  ],
                                ),
                              ),
                            )
                          : ListView.separated(
                              itemCount:
                                  data.folders.length + data.books.length,
                              separatorBuilder: (_, _) =>
                                  const Divider(height: 1),
                              itemBuilder: (_, index) =>
                                  index < data.folders.length
                                  ? tile(folders, data.folders[index])
                                  : tile(
                                      books,
                                      data.books[index - data.folders.length],
                                    ),
                            ),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
    final page = PopScope(
      canPop: folderId == null,
      onPopInvokedWithResult: (popped, _) async {
        if (popped || folderId == null) return;
        final row = await store.get(folders, folderId!);
        if (mounted) go(row?['parentId'] as String?);
      },
      child: shelf,
    );
    return Platform.isWindows
        ? DropTarget(
            onDragDone: (event) {
              if (event.files.length != 1 ||
                  !event.files.single.name.toLowerCase().endsWith('.json')) {
                notice(context, 'JSON 백업 파일 하나를 놓아 주세요.');
              } else {
                receive(event.files.single.path);
              }
            },
            child: page,
          )
        : page;
  }
}

class NameDialog extends StatefulWidget {
  const NameDialog({super.key, required this.label, this.initial});
  final String label;
  final String? initial;
  @override
  State<NameDialog> createState() => _NameDialogState();
}

class _NameDialogState extends State<NameDialog> {
  late final controller = TextEditingController(text: widget.initial);
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  void save() {
    final name = controller.text.trim();
    if (name.isNotEmpty) Navigator.pop(context, name);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(
      widget.initial == null ? '새 ${widget.label}' : '${widget.label} 이름 바꾸기',
    ),
    content: TextField(
      autofocus: true,
      controller: controller,
      decoration: const InputDecoration(labelText: '이름'),
      onChanged: (_) => setState(() {}),
      onSubmitted: (_) => save(),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('취소'),
      ),
      FilledButton(
        onPressed: controller.text.trim().isEmpty ? null : save,
        child: const Text('저장'),
      ),
    ],
  );
}

class Destination {
  const Destination(this.id);
  final String? id;
}

Future<Destination?> chooseDestination(
  BuildContext context,
  Store store,
  String table, {
  String? current,
  String? exclude,
  bool allowHome = false,
}) async {
  final possible = orderedFolders(await store.allFolders());
  final hidden = <String?>{if (exclude != null) exclude};
  final names = <String?, String>{null: '홈'};
  final options = <(String?, String)>[
    if (allowHome && current != null) (null, '홈'),
  ];
  for (final folder in possible) {
    final id = folder['id'] as String;
    final parent = folder['parentId'] as String?;
    if (hidden.contains(id) || hidden.contains(parent)) {
      hidden.add(id);
      continue;
    }
    final label = names[id] = '${names[parent]} › ${folder['name']}';
    if (table == folders && current != id) options.add((id, label));
    if (table == books) {
      for (final book in await store.children(books, id)) {
        if (book['id'] != current)
          options.add((book['id'] as String, '$label › ${book['name']}'));
      }
    }
  }
  if (!context.mounted) return null;
  return showDialog<Destination>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('이동할 위치'),
      content: SizedBox(
        width: 420,
        child: options.isEmpty
            ? const Text('옮길 수 있는 위치가 없어요.')
            : ListView.builder(
                shrinkWrap: true,
                itemCount: options.length,
                itemBuilder: (context, i) => ListTile(
                  title: Text(options[i].$2),
                  onTap: () =>
                      Navigator.pop(context, Destination(options[i].$1)),
                ),
              ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('취소'),
        ),
      ],
    ),
  );
}
