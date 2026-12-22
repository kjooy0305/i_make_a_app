import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'shelf.dart';
import 'store.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  try {
    final store = await Store.open();
    runApp(WordbookApp(store: store, prefs: await store.preferences()));
  } catch (_) {
    runApp(
      const MaterialApp(
        home: Scaffold(
          body: Center(child: Text('단어장을 열지 못했어요. 앱을 다시 실행해 주세요.')),
        ),
      ),
    );
  }
}

class WordbookApp extends StatefulWidget {
  const WordbookApp({super.key, required this.store, required this.prefs});
  final Store store;
  final Map<String, String> prefs;

  @override
  State<WordbookApp> createState() => _WordbookAppState();
}

class _WordbookAppState extends State<WordbookApp> {
  late final prefs = Map<String, String>.of(widget.prefs);

  @override
  Widget build(BuildContext context) {
    ThemeData theme(Brightness brightness) {
      final colors = ColorScheme.fromSeed(
        seedColor: const Color(0xff276773),
        brightness: brightness,
      );
      return ThemeData(
        colorScheme: colors,
        scaffoldBackgroundColor: brightness == Brightness.light
            ? const Color(0xfff1f7f9)
            : colors.surface,
        dividerTheme: DividerThemeData(color: colors.outlineVariant),
        inputDecorationTheme: const InputDecorationTheme(
          border: OutlineInputBorder(),
          isDense: true,
        ),
      );
    }

    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: '나만의 단어장',
      locale: const Locale('ko'),
      supportedLocales: const [Locale('ko')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      theme: theme(Brightness.light),
      darkTheme: theme(Brightness.dark),
      themeMode: ThemeMode.values.firstWhere(
        (mode) => mode.name == prefs['theme'],
        orElse: () => ThemeMode.system,
      ),
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(
          textScaler: TextScaler.linear(
            (double.tryParse(prefs['scale'] ?? '') ?? 1)
                .clamp(0.85, 1.4)
                .toDouble(),
          ),
        ),
        child: child!,
      ),
      home: Shelf(
        store: widget.store,
        prefs: prefs,
        setPref: (key, value) async {
          await widget.store.setPref(key, value);
          if (mounted) setState(() => prefs[key] = value);
        },
      ),
    );
  }
}
