import 'dart:convert';
import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite/sqflite.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'backup.dart';

const _parents = {folders: 'parentId', books: 'folderId', words: 'wordbookId'};

class Store {
  Store(this.db);
  final Database db;

  static Future<Store> open({
    String? location,
    DatabaseFactory? factory,
  }) async {
    if (factory == null && Platform.isWindows) sqfliteFfiInit();
    final file =
        location ??
        path.join(
          (await getApplicationSupportDirectory()).path,
          'wordbook.sqlite3',
        );
    if (file != inMemoryDatabasePath)
      await Directory(path.dirname(file)).create(recursive: true);
    final database = await (factory ?? (Platform.isWindows ? databaseFactoryFfi : databaseFactory)).openDatabase(
      file,
      options: OpenDatabaseOptions(
        version: 1,
        onConfigure: (db) async => db.execute('PRAGMA foreign_keys = ON'),
        onCreate: (db, _) async {
          await db.execute(
            'CREATE TABLE $folders (id TEXT PRIMARY KEY, parent TEXT REFERENCES $folders(id) DEFERRABLE INITIALLY DEFERRED, payload TEXT NOT NULL)',
          );
          await db.execute(
            'CREATE TABLE $books (id TEXT PRIMARY KEY, parent TEXT NOT NULL REFERENCES $folders(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED, payload TEXT NOT NULL)',
          );
          await db.execute(
            'CREATE TABLE $words (id TEXT PRIMARY KEY, parent TEXT NOT NULL REFERENCES $books(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED, payload TEXT NOT NULL)',
          );
          await db.execute(
            'CREATE TABLE $records (id TEXT PRIMARY KEY REFERENCES $words(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED, payload TEXT NOT NULL)',
          );
          await db.execute(
            'CREATE TABLE prefs (key TEXT PRIMARY KEY, val TEXT NOT NULL)',
          );
          for (final table in _parents.keys) {
            await db.execute('CREATE INDEX ${table}_parent ON $table(parent)');
          }
        },
      ),
    );
    return Store(database);
  }

  Future<Map<String, String>> preferences() async => {
    for (final row in await db.query('prefs'))
      row['key'] as String: row['val'] as String,
  };
  Future<void> setPref(String key, String value) async {
    await db.insert('prefs', {
      'key': key,
      'val': value,
    }, conflictAlgorithm: ConflictAlgorithm.replace);
  }

  static Entry _decode(Map<String, Object?> row) =>
      jsonDecode(row['payload'] as String) as Entry;

  Future<Entry?> get(String table, String id) async {
    final rows = await db.query(table, where: 'id = ?', whereArgs: [id]);
    return rows.isEmpty ? null : _decode(rows.single);
  }

  Future<List<Entry>> children(String table, String? parent) async {
    final rows = await db.query(
      table,
      where: parent == null ? 'parent IS NULL' : 'parent = ?',
      whereArgs: parent == null ? null : [parent],
      orderBy: 'rowid',
    );
    return rows.map(_decode).toList();
  }

  Future<List<Entry>> allFolders() async =>
      (await db.query(folders)).map(_decode).toList();

  Future<void> save(String table, Entry entry) => db.transaction((tx) async {
    if (table == folders && entry['parentId'] != null) {
      final blocked = await _subtree(tx, entry['id'] as String);
      if (blocked.any((row) => row['id'] == entry['parentId'])) {
        throw const FormatException('폴더를 자기 자신이나 하위 폴더로 옮길 수 없어요.');
      }
    }
    await _write(tx, table, entry);
  });

  static Future<void> _write(
    DatabaseExecutor executor,
    String table,
    Entry entry,
  ) async {
    final id = rowId(table, entry);
    final data = {
      'payload': jsonEncode(entry),
      if (_parents.containsKey(table)) 'parent': entry[_parents[table]],
    };
    final updated = await executor.update(
      table,
      data,
      where: 'id = ?',
      whereArgs: [id],
    );
    if (updated == 0) await executor.insert(table, {'id': id, ...data});
  }

  static Future<List<Map<String, Object?>>> _subtree(
    DatabaseExecutor tx,
    String root,
  ) => tx.rawQuery(
    '''
    WITH RECURSIVE tree(id, depth) AS (
      SELECT ?, 0 UNION ALL SELECT f.id, tree.depth + 1 FROM $folders f JOIN tree ON f.parent = tree.id
    ) SELECT id FROM tree ORDER BY depth DESC
  ''',
    [root],
  );

  Future<({int folders, int books, int words})> countUnder(
    String table,
    String id,
  ) async {
    if (table == books) {
      final n = await db.rawQuery(
        'SELECT COUNT(*) FROM $words WHERE parent = ?',
        [id],
      );
      return (folders: 0, books: 0, words: Sqflite.firstIntValue(n) ?? 0);
    }
    final rows = (await db.rawQuery(
      '''
      WITH RECURSIVE tree(id) AS (
        SELECT ? UNION ALL SELECT f.id FROM $folders f JOIN tree ON f.parent = tree.id
      ), matchingBooks(id) AS (SELECT id FROM $books WHERE parent IN (SELECT id FROM tree))
      SELECT (SELECT COUNT(*) - 1 FROM tree) AS f, (SELECT COUNT(*) FROM matchingBooks) AS b,
        (SELECT COUNT(*) FROM $words WHERE parent IN (SELECT id FROM matchingBooks)) AS w
    ''',
      [id],
    )).single;
    return (
      folders: rows['f'] as int,
      books: rows['b'] as int,
      words: rows['w'] as int,
    );
  }

  Future<void> remove(String table, String id) => db.transaction((tx) async {
    if (table == folders) {
      final batch = tx.batch();
      for (final row in await _subtree(tx, id)) {
        batch.delete(folders, where: 'id = ?', whereArgs: [row['id']]);
      }
      await batch.commit(noResult: true);
    } else {
      await tx.delete(table, where: 'id = ?', whereArgs: [id]);
    }
  });

  Future<Snapshot> snapshot() => db.transaction(_readSnapshot);

  static Future<Snapshot> _readSnapshot(DatabaseExecutor executor) async =>
      Snapshot({
        for (final table in tables)
          table: (await executor.query(table)).map(_decode).toList(),
      });

  Future<ImportPlan> restore(
    Snapshot input,
    ImportMode mode, {
    required bool protectNewer,
  }) => db.transaction((tx) async {
    final plan = planImport(
      await _readSnapshot(tx),
      input,
      mode,
      protectNewer: protectNewer,
    );
    for (final table in tables) {
      for (final row in plan.changes[table]) {
        await _write(tx, table, row);
      }
    }
    return plan;
  });
}
