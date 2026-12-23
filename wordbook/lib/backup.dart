import 'dart:convert';

import 'package:uuid/uuid.dart';

typedef Entry = Map<String, dynamic>;
const schemaVersion = 1;
const folders = 'folders';
const books = 'wordbooks';
const words = 'words';
const records = 'studyRecords';
const tables = [folders, books, words, records];
const uuid = Uuid();
String now() => DateTime.now().toUtc().toIso8601String();
String rowId(String table, Entry entry) =>
    entry[table == records ? 'wordId' : 'id'] as String;

class Snapshot {
  Snapshot([Map<String, List<Entry>>? rows])
    : rows = rows ?? {for (final table in tables) table: []};
  final Map<String, List<Entry>> rows;
  List<Entry> operator [](String table) => rows[table]!;

  String encode() => const JsonEncoder.withIndent(
    '  ',
  ).convert({'schemaVersion': schemaVersion, ...rows});

  factory Snapshot.decode(String source) {
    final value = jsonDecode(
      source.startsWith('\ufeff') ? source.substring(1) : source,
    );
    if (value is! Map<String, dynamic> ||
        value['schemaVersion'] != schemaVersion) {
      throw const FormatException('지원하는 백업 형식(schemaVersion 1)이 아니에요.');
    }
    final output = Snapshot();
    final ids = <String, Set<String>>{};
    for (final table in tables) {
      final input = value[table] ?? (table == records ? [] : null);
      if (input is! List) throw const FormatException('백업에 필요한 항목 목록이 없어요.');
      final seen = ids[table] = {};
      for (final raw in input) {
        if (raw is! Map<String, dynamic>)
          throw const FormatException('백업 항목 형식이 잘못됐어요.');
        final idKey = table == records ? 'wordId' : 'id';
        final id = _id(raw[idKey]);
        if (!seen.add(id))
          throw const FormatException('파일 안에 같은 ID가 두 번 들어 있어요.');
        final entry = <String, dynamic>{idKey: id};
        if (table != records) {
          entry['createdAt'] = _time(raw['createdAt']);
          entry['updatedAt'] = _time(raw['updatedAt']);
        }
        switch (table) {
          case folders:
            entry['name'] = _text(raw['name']);
            entry['parentId'] = raw['parentId'] == null
                ? null
                : _id(raw['parentId']);
          case books:
            entry['name'] = _text(raw['name']);
            entry['folderId'] = _id(raw['folderId']);
          case words:
            entry['wordbookId'] = _id(raw['wordbookId']);
            entry['term'] = _text(raw['term']);
            final meanings = _texts(raw['meanings']);
            if (meanings.isEmpty) throw const FormatException('뜻이 없는 단어가 있어요.');
            entry['meanings'] = meanings;
            for (final key in ['memo', 'example']) {
              if (raw[key] != null && raw[key] is! String)
                throw const FormatException('메모 또는 예문 형식이 잘못됐어요.');
              if (raw[key] is String && (raw[key] as String).trim().isNotEmpty)
                entry[key] = raw[key];
            }
            if (raw['tags'] != null) {
              final tags = _texts(raw['tags']);
              if (tags.isNotEmpty) entry['tags'] = tags;
            }
          case records:
            for (final key in ['correctCount', 'wrongCount']) {
              final n = raw[key];
              if (n is! int || n < 0)
                throw const FormatException('학습 횟수 형식이 잘못됐어요.');
              entry[key] = n;
            }
            entry['lastStudiedAt'] = _time(raw['lastStudiedAt']);
        }
        output[table].add(entry);
      }
    }
    output.rows[folders] = orderedFolders(output[folders]);
    for (final (child, key, parent) in [
      (books, 'folderId', folders),
      (words, 'wordbookId', books),
      (records, 'wordId', words),
    ]) {
      if (output[child].any((row) => !ids[parent]!.contains(row[key]))) {
        throw const FormatException('상위 항목이 빠진 백업이에요.');
      }
    }
    return output;
  }

  Snapshot scope({
    String? folderId,
    String? bookId,
    bool includeRecords = true,
  }) {
    final result = Snapshot();
    final parentMap = {
      for (final row in this[folders]) row['id']: row['parentId'],
    };
    final chosenFolders = <dynamic>{};
    if (folderId != null) {
      for (final row in orderedFolders(this[folders])) {
        if (row['id'] == folderId || chosenFolders.contains(row['parentId']))
          chosenFolders.add(row['id']);
      }
    }
    result[books].addAll(
      this[books].where(
        (row) => bookId != null
            ? row['id'] == bookId
            : folderId == null || chosenFolders.contains(row['folderId']),
      ),
    );
    if (folderId == null && bookId == null)
      chosenFolders.addAll(parentMap.keys);
    dynamic ancestor = bookId == null
        ? (folderId == null ? null : parentMap[folderId])
        : (result[books].isEmpty ? null : result[books].first['folderId']);
    while (ancestor != null) {
      chosenFolders.add(ancestor);
      ancestor = parentMap[ancestor];
    }
    result[folders].addAll(
      this[folders].where((row) => chosenFolders.contains(row['id'])),
    );
    final chosenBooks = result[books].map((row) => row['id']).toSet();
    result[words].addAll(
      this[words].where((row) => chosenBooks.contains(row['wordbookId'])),
    );
    if (includeRecords) {
      final chosenWords = result[words].map((row) => row['id']).toSet();
      result[records].addAll(
        this[records].where((row) => chosenWords.contains(row['wordId'])),
      );
    }
    return result;
  }
}

String _id(dynamic value) {
  if (value is! String ||
      !RegExp(
        r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$',
      ).hasMatch(value)) {
    throw const FormatException('ID 형식이 잘못됐어요.');
  }
  return value.toLowerCase();
}

String _text(dynamic value) {
  if (value is! String || value.trim().isEmpty)
    throw const FormatException('이름, 단어 또는 뜻이 비어 있어요.');
  return value;
}

List<String> _texts(dynamic value) {
  if (value is! List) throw const FormatException('뜻 또는 태그가 목록 형식이 아니에요.');
  return value.map(_text).toList();
}

String _time(dynamic value) {
  if (value is! String ||
      DateTime.tryParse(value) == null ||
      !RegExp(
        r'T.*(?:Z|[+-]\d\d:?\d\d)$',
        caseSensitive: false,
      ).hasMatch(value)) {
    throw const FormatException('백업의 날짜 형식이 잘못됐어요.');
  }
  return value;
}

List<Entry> orderedFolders(List<Entry> entries) {
  final children = <String?, List<Entry>>{};
  for (final row in entries) {
    (children[row['parentId'] as String?] ??= []).add(row);
  }
  final ordered = [...?children[null]];
  for (var i = 0; i < ordered.length; i++) {
    ordered.addAll(children[ordered[i]['id']] ?? []);
  }
  if (ordered.length != entries.length)
    throw const FormatException('폴더 경로에 순환이 있거나 상위 폴더가 없어요.');
  return ordered;
}

enum ImportMode { skip, overwrite, copy, merge }

class ImportPlan {
  ImportPlan(this.changes, this.added, this.duplicates);
  final Snapshot changes;
  final int added;
  final int duplicates;
}

bool _newer(String first, String second) =>
    DateTime.parse(first).isAfter(DateTime.parse(second));

ImportPlan planImport(
  Snapshot base,
  Snapshot input,
  ImportMode mode, {
  bool protectNewer = true,
}) {
  final changes = Snapshot();
  final remap = <String, Map<String, String>>{};
  final ignoredRecords = <String>{};
  final copiedBooks = <String>{};
  var added = 0;
  var duplicates = 0;
  for (final (table, parentKey, parentTable, labelKey) in [
    (folders, 'parentId', folders, 'name'),
    (books, 'folderId', folders, 'name'),
    (words, 'wordbookId', books, 'term'),
  ]) {
    final mapping = remap[table] = {};
    final indexed = {for (final row in base[table]) rowId(table, row): row};
    final original = Map<String, Entry>.of(indexed);
    final explicit = input[table].map((row) => rowId(table, row)).toSet();
    final fallbackUsed = <String>{};
    final paths = <String, Set<String>>{};
    String key(Entry row) =>
        jsonEncode([row[parentKey], (row[labelKey] as String).trim()]);
    void place(Entry row) {
      final id = rowId(table, row);
      indexed[id] = row;
    }

    for (final row in base[table]) {
      (paths[key(row)] ??= {}).add(rowId(table, row));
    }
    final reserved = {
      ...indexed.keys,
      for (final row in input[table]) rowId(table, row),
    };
    String fresh() {
      var id = uuid.v4();
      while (!reserved.add(id)) {
        id = uuid.v4();
      }
      return id;
    }

    for (final raw
        in table == folders ? orderedFolders(input[table]) : input[table]) {
      final sourceId = rowId(table, raw);
      final parent = raw[parentKey] as String?;
      final mappedParent = parent == null ? null : remap[parentTable]![parent]!;
      final incoming = {...raw, parentKey: mappedParent};
      // A copied wordbook owns a fresh set of word IDs, even when the original IDs already exist.
      final isolated = table == words && copiedBooks.contains(mappedParent);
      Entry? match = isolated ? null : original[sourceId];
      if (!isolated && match == null) {
        for (final candidate in paths[key(incoming)] ?? const <String>{}) {
          if (!explicit.contains(candidate) && fallbackUsed.add(candidate)) {
            match = original[candidate];
            break;
          }
        }
      }
      if (match == null) {
        final id = indexed.containsKey(sourceId) ? fresh() : sourceId;
        incoming['id'] = id;
        mapping[sourceId] = id;
        place(incoming);
        changes[table].add(incoming);
        added++;
        continue;
      }
      duplicates++;
      final target = rowId(table, match);
      mapping[sourceId] = target;
      if (mode == ImportMode.copy && table != folders) {
        final id = fresh();
        if (table == books) copiedBooks.add(id);
        final copyLabel = table == books
            ? '${incoming[labelKey]} (복사본)'
            : incoming[labelKey];
        final copy = {...incoming, 'id': id, labelKey: copyLabel};
        mapping[sourceId] = id;
        place(copy);
        changes[table].add(copy);
      } else if (mode == ImportMode.overwrite &&
          (!protectNewer ||
              _newer(
                incoming['updatedAt'] as String,
                match['updatedAt'] as String,
              ))) {
        final replacement = {...incoming, 'id': target};
        place(replacement);
        changes[table].add(replacement);
      } else if (mode == ImportMode.merge && table == words) {
        final latest = _newer(
          incoming['updatedAt'] as String,
          match['updatedAt'] as String,
        );
        final merged = {
          ...match,
          'meanings': {
            ...(match['meanings'] as List),
            ...(incoming['meanings'] as List),
          }.toList(),
        };
        for (final field in ['memo', 'example']) {
          if (incoming.containsKey(field) &&
              (latest || !merged.containsKey(field)))
            merged[field] = incoming[field];
        }
        if (match.containsKey('tags') || incoming.containsKey('tags')) {
          merged['tags'] = {
            ...?(match['tags'] as List?),
            ...?(incoming['tags'] as List?),
          }.toList();
        }
        if (latest) merged['updatedAt'] = incoming['updatedAt'];
        place(merged);
        changes[table].add(merged);
      } else if (mode == ImportMode.skip && table == words) {
        ignoredRecords.add(sourceId);
      }
    }
    if (table == folders) orderedFolders(indexed.values.toList());
  }
  final oldRecords = {
    for (final row in base[records]) rowId(records, row): row,
  };
  for (final row in input[records]) {
    final source = rowId(records, row);
    if (ignoredRecords.contains(source)) continue;
    final target = remap[words]![source]!;
    final old = oldRecords[target];
    if (old == null ||
        (mode == ImportMode.overwrite && !protectNewer) ||
        ((mode == ImportMode.merge || mode == ImportMode.overwrite) &&
            _newer(
              row['lastStudiedAt'] as String,
              old['lastStudiedAt'] as String,
            ))) {
      final replacement = {...row, 'wordId': target};
      changes[records].add(replacement);
      oldRecords[target] = replacement;
    }
  }
  return ImportPlan(changes, added, duplicates);
}
