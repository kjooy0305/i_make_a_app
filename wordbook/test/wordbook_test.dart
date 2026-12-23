import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:personal_wordbook/backup.dart';
import 'package:personal_wordbook/main.dart';
import 'package:personal_wordbook/store.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

const old = '2025-01-01T00:00:00Z';
const newer = '2025-02-01T00:00:00Z';

Entry entry(Entry values, [String stamp = old]) => {
  'id': uuid.v4(),
  ...values,
  'createdAt': stamp,
  'updatedAt': stamp,
};

Snapshot sample() {
  final root = entry({'name': '국어', 'parentId': null});
  final child = entry({'name': '1단원', 'parentId': root['id']});
  final book = entry({'name': '용어', 'folderId': child['id']});
  final word = entry({
    'term': '비유',
    'meanings': ['빗대어 표현하기', '견주기'],
    'wordbookId': book['id'],
    'tags': ['문학'],
  });
  return Snapshot({
    folders: [root, child],
    books: [book],
    words: [word],
    records: [
      {
        'wordId': word['id'],
        'correctCount': 3,
        'wrongCount': 1,
        'lastStudiedAt': old,
      },
    ],
  });
}

void main() {
  sqfliteFfiInit();

  test(
    'scoped JSON round trip preserves IDs, strings, ancestors, and record choice',
    () {
      final input = sample();
      final scoped = input.scope(
        bookId: input[books].single['id'] as String,
        includeRecords: false,
      );
      final decoded = Snapshot.decode('\ufeff${scoped.encode()}');
      expect(decoded[folders], input[folders]);
      expect(decoded[words], input[words]);
      expect(decoded[records], isEmpty);
      expect(Snapshot.decode(input.encode())[records], input[records]);
      final duplicateTerm = {...input[words].single, 'id': uuid.v4()};
      input[words].add(duplicateTerm);
      final fresh = planImport(Snapshot(), input, ImportMode.skip);
      expect(fresh.changes[words], input[words]);
      expect(fresh.added, 5);
    },
  );

  test(
    'matches by location after IDs, protects newer edits and merges separate meanings',
    () {
      final base = sample();
      final input = sample();
      input[words].single['meanings'] = ['다른 의미'];
      base[words].single['updatedAt'] = newer;
      final skipped = planImport(base, input, ImportMode.skip);
      expect(skipped.added, 0);
      expect(skipped.duplicates, 4);
      expect(skipped.changes[words], isEmpty);
      expect(
        planImport(base, input, ImportMode.overwrite).changes[words],
        isEmpty,
      );
      expect(
        planImport(
          base,
          input,
          ImportMode.overwrite,
          protectNewer: false,
        ).changes[words].single['meanings'],
        ['다른 의미'],
      );
      final merged = planImport(
        base,
        input,
        ImportMode.merge,
      ).changes[words].single;
      expect(merged['id'], base[words].single['id']);
      expect(merged['meanings'], ['빗대어 표현하기', '견주기', '다른 의미']);
      final copied = planImport(base, base, ImportMode.copy).changes;
      expect(copied[books].single['name'], '용어 (복사본)');
      expect(copied[words].single['wordbookId'], copied[books].single['id']);
      expect(copied[records].single['wordId'], copied[words].single['id']);
      expect(copied[words].single['id'], isNot(base[words].single['id']));
    },
  );

  test('rejects invalid relationships and future schema versions', () {
    final input = sample();
    expect(
      () => Snapshot.decode(
        input.encode().replaceFirst('"schemaVersion": 1', '"schemaVersion": 2'),
      ),
      throwsFormatException,
    );
    input[folders].first['parentId'] = input[folders].last['id'];
    expect(() => Snapshot.decode(input.encode()), throwsFormatException);
  });

  test(
    'SQLite survives reopening, rejects cycles, and deletes dependent records',
    () async {
      final temp = await Directory.systemTemp.createTemp('wordbook-test-');
      addTearDown(() => temp.delete(recursive: true));
      final location = '${temp.path}/test.sqlite3';
      final input = sample();
      var store = await Store.open(
        location: location,
        factory: databaseFactoryFfi,
      );
      await store.restore(input, ImportMode.skip, protectNewer: true);
      await store.setPref('theme', 'dark');
      await store.db.close();
      store = await Store.open(location: location, factory: databaseFactoryFfi);
      addTearDown(store.db.close);
      expect((await store.preferences())['theme'], 'dark');
      expect((await store.snapshot())[records], input[records]);
      final root = input[folders].first;
      final id = root['id'] as String;
      await expectLater(
        store.save(folders, {...root, 'parentId': input[folders].last['id']}),
        throwsFormatException,
      );
      expect(await store.countUnder(folders, id), (
        folders: 1,
        books: 1,
        words: 1,
      ));
      await store.remove(folders, id);
      expect(
        (await store.snapshot()).rows.values.every((rows) => rows.isEmpty),
        isTrue,
      );
    },
  );

  for (final (label, size) in [
    ('mobile', const Size(390, 780)),
    ('desktop', const Size(1100, 720)),
  ]) {
    testWidgets(
      '$label word form saves with Enter, clears input, returns focus and searches meanings',
      (tester) async {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final store = await Store.open(
          location: inMemoryDatabasePath,
          factory: databaseFactoryFfiNoIsolate,
        );
        addTearDown(store.db.close);
        final seed = sample();
        await store.restore(seed, ImportMode.skip, protectNewer: true);
        final bookId = seed[books].single['id'] as String;
        Future<void> waitForAsync() async {
          await tester.runAsync(() async {
            await Future<void>.delayed(const Duration(milliseconds: 160));
          });
          await tester.pumpAndSettle();
        }

        final boundaryKey = GlobalKey();
        await tester.pumpWidget(
          RepaintBoundary(
            key: boundaryKey,
            child: WordbookApp(store: store, prefs: {'recent': bookId}),
          ),
        );
        await waitForAsync();
        await tester.tap(find.text('최근 단어장 이어서 열기'));
        await waitForAsync();
        await tester.enterText(find.byType(TextField).at(0), '정의');
        await tester.testTextInput.receiveAction(TextInputAction.next);
        await tester.pump();
        await tester.enterText(find.byType(TextField).at(1), '뜻을 밝힘');
        await tester.runAsync(() async {
          await tester.testTextInput.receiveAction(TextInputAction.done);
          await Future<void>.delayed(const Duration(milliseconds: 120));
        });
        await waitForAsync();
        expect(find.textContaining('저장하지 못했어요'), findsNothing);
        final field = tester.widget<TextField>(find.byType(TextField).first);
        expect(field.controller!.text, isEmpty);
        expect(field.focusNode!.hasFocus, isTrue);
        final saved = await tester.runAsync(
          () => store.children(words, bookId),
        );
        expect(saved!.map((row) => row['term']), contains('정의'));
        await waitForAsync();
        expect(
          find.text('뜻을 밝힘'),
          findsOneWidget,
          reason: tester.allWidgets
              .whereType<Text>()
              .map((w) => w.data)
              .toList()
              .toString(),
        );
        await tester.tap(find.byTooltip('단어와 뜻 검색'));
        await tester.pumpAndSettle();
        await tester.enterText(find.byType(TextField).first, '밝힘');
        await tester.pumpAndSettle();
        expect(find.text('정의'), findsOneWidget);
        expect(find.text('비유'), findsNothing);
        final screenshotDir = Platform.environment['WORDBOOK_SCREENSHOTS'];
        if (screenshotDir != null) {
          final boundary =
              boundaryKey.currentContext!.findRenderObject()!
                  as RenderRepaintBoundary;
          await tester.runAsync(() async {
            final image = await boundary.toImage();
            final png = (await image.toByteData(
              format: ui.ImageByteFormat.png,
            ))!;
            await File(
              '$screenshotDir/wordbook-$label.png',
            ).writeAsBytes(png.buffer.asUint8List());
            image.dispose();
          });
        }
      },
    );
  }
}
