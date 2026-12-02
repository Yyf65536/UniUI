import 'package:flutter/material.dart';

void main() => runApp(const UniUISmokeTest());

class UniUISmokeTest extends StatelessWidget {
  const UniUISmokeTest({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        backgroundColor: const Color(0xfffdf2f8),
        body: Center(
          child: Container(
            width: 315,
            padding: const EdgeInsets.all(28),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(24),
              boxShadow: const [
                BoxShadow(color: Color(0x299d174d), blurRadius: 32, offset: Offset(0, 18)),
              ],
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('UniUI', style: TextStyle(fontSize: 34, fontWeight: FontWeight.w800, color: Color(0xff831843))),
                const SizedBox(height: 12),
                const Text('Flutter automated rendering is ready.', style: TextStyle(fontSize: 16, height: 1.5, color: Color(0xff475569))),
                const SizedBox(height: 18),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  decoration: BoxDecoration(color: const Color(0xffdb2777), borderRadius: BorderRadius.circular(999)),
                  child: const Text('Flutter Web smoke test', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
