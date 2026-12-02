import 'package:flutter/material.dart';

void main() => runApp(const RendererPlaceholder());

class RendererPlaceholder extends StatelessWidget {
  const RendererPlaceholder({super.key});

  @override
  Widget build(BuildContext context) {
    return const MaterialApp(home: Scaffold(body: Center(child: Text('UniUI Flutter renderer'))));
  }
}
