import 'package:flutter_test/flutter_test.dart';
import 'package:uniui_flutter_renderer/main.dart';

void main() {
  testWidgets('runner placeholder renders', (WidgetTester tester) async {
    await tester.pumpWidget(const RendererPlaceholder());
    expect(find.text('UniUI Flutter renderer'), findsOneWidget);
  });
}
