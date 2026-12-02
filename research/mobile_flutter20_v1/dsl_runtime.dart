// Frozen v17 unified DSL Flutter backend. Development transfer, not an eval.
// No model calls, coordinate fitting, content removal, or content clipping.
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';

typedef DslAction = void Function(String id);
typedef DslInput = void Function(String id, String value);
typedef _Map = Map<String, dynamic>;
_Map _map(dynamic x) => Map<String, dynamic>.from(x as Map);
double _num(dynamic x, [double fallback = 0]) =>
    x == null ? fallback : (x as num).toDouble();
Color _color(dynamic x, [Color fallback = Colors.transparent]) => x == null
    ? fallback
    : Color(0xff000000 | int.parse((x as String).substring(1), radix: 16));
double? _length(dynamic x, double reference) => x == null
    ? null
    : x is num
    ? x.toDouble()
    : reference.isFinite
    ? double.parse((x as String).replaceAll('%', '')) * reference / 100
    : null;
const _icons = <String, IconData>{
  'arrow-back': Icons.arrow_back,
  'chevron-left': Icons.chevron_left,
  'arrow-drop-down': Icons.arrow_drop_down,
  'search': Icons.search,
  'add': Icons.add,
  'info-outline': Icons.info_outline,
  'check': Icons.check,
  'close': Icons.close,
  'person-outline': Icons.person_outline,
};
const _numeric = {
  'width',
  'minWidth',
  'maxWidth',
  'height',
  'minHeight',
  'flex',
  'gap',
  'padding',
  'paddingTop',
  'paddingBottom',
  'paddingLeft',
  'paddingRight',
  'marginTop',
  'marginBottom',
  'marginLeft',
  'marginRight',
  'borderWidth',
  'borderBottomWidth',
  'borderRadius',
  'fontSize',
  'lineHeight',
};
const _colors = {
  'backgroundColor',
  'color',
  'borderColor',
  'borderBottomColor',
};
const _textStyles = {
  'color',
  'fontSize',
  'lineHeight',
  'fontWeight',
  'fontFamily',
  'textAlign',
  'textDecorationLine',
};
const _enums = <String, Set<String>>{
  'alignItems': {'flex-start', 'center', 'flex-end', 'stretch'},
  'alignSelf': {'flex-start', 'center', 'flex-end', 'stretch'},
  'justifyContent': {
    'flex-start',
    'center',
    'flex-end',
    'space-between',
    'space-around',
  },
  'textAlign': {'left', 'center', 'right'},
  'fontWeight': {
    'normal',
    'bold',
    '100',
    '200',
    '300',
    '400',
    '500',
    '600',
    '700',
    '800',
    '900',
  },
  'textDecorationLine': {'none', 'underline'},
  'flexWrap': {'wrap', 'nowrap'},
  'fontFamily': {'system', 'serif', 'monospace'},
};
void _require(bool valid, String message) {
  if (!valid) throw FormatException(message);
}

/// Validate JSON passed directly to the runtime, including styles and topology.
/// Metadata (bindings, source evidence) is retained and never interpreted as UI.
void validateDsl(_Map dsl) {
  _require(dsl['schema'] == 'uniui-viewport-v4', 'UNIFIED_SCHEMA');
  final canvas = dsl['canvas'] as List;
  _require(
    canvas.length == 2 && canvas.every((x) => x is num && x.isFinite && x > 0),
    'CANVAS',
  );
  bool color(dynamic x) =>
      x is String && RegExp(r'^#[0-9a-fA-F]{6}$').hasMatch(x);
  final bg = _map(dsl['background']);
  _require(
    bg.keys.every({'color', 'gradient'}.contains) && color(bg['color']),
    'BACKGROUND',
  );
  if (bg.containsKey('gradient')) {
    final gr = _map(bg['gradient']);
    final cs = gr['colors'] as List;
    final ls = gr['locations'] as List;
    _require(
      gr.length == 2 &&
          cs.length >= 2 &&
          cs.length <= 6 &&
          cs.length == ls.length &&
          cs.every(color),
      'GRADIENT',
    );
    double prev = 0;
    for (final x in ls) {
      _require(
        x is num && x.isFinite && x >= prev && x <= 1,
        'GRADIENT_LOCATION',
      );
      prev = _num(x);
    }
  }
  final components = (dsl['components'] as List).map(_map).toList();
  final groups = <String, _Map>{};
  final names = <String>{};
  for (final c in components) {
    final id = c['id'] as String;
    _require(
      id != 'uniform-viewport' && !groups.containsKey(id),
      'DUPLICATE_GROUP',
    );
    groups[id] = c;
    _require(
      c['component'] is String && names.add(c['component']),
      'COMPONENT_NAME',
    );
    _require({'row', 'column'}.contains(c['root']['kind']), 'ROOT_LAYOUT');
  }
  _require(groups.isNotEmpty, 'COMPONENTS');
  final ids = <String>{'uniform-viewport', ...groups.keys};
  int count = 0;
  void node(_Map n, int depth) {
    final k = n['kind'];
    final id = n['id'];
    _require(depth <= 10 && ++count <= 250, 'NODE_DEPTH_OR_COUNT');
    _require(
      id is String &&
          RegExp(r'^[A-Za-z][A-Za-z0-9_-]{0,63}$').hasMatch(id) &&
          ids.add(id),
      'NODE_ID',
    );
    const fields = <String, Set<String>>{
      'row': {},
      'column': {},
      'separator': {},
      'text': {'text'},
      'icon': {'icon'},
      'input': {
        'placeholder',
        'value',
        'placeholderColor',
        'disabled',
        'keyboardType',
        'secureTextEntry',
      },
      'button': {'action', 'disabled', 'layout'},
      'checkbox': {'action', 'disabled', 'checked'},
    };
    _require(fields.containsKey(k), 'NODE_KIND:$k');
    _require(
      n.keys.every(
        {'id', 'kind', 'role', 'style', 'children', ...fields[k]!}.contains,
      ),
      'KIND_SPECIFIC_FIELDS:$id',
    );
    _require(
      n['role'] is String && (n['role'] as String).trim().isNotEmpty,
      'NODE_ROLE:$id',
    );
    final s = _map(n['style'] ?? {});
    for (final e in s.entries) {
      final key = e.key;
      final v = e.value;
      _require(
        _numeric.contains(key) ||
            _colors.contains(key) ||
            _enums.containsKey(key),
        'STYLE_UNSUPPORTED:$key',
      );
      _require(
        {'text', 'input', 'icon'}.contains(k) ||
            !_textStyles.contains(key) ||
            (k == 'checkbox' && key == 'color'),
        'STYLE_COMPONENT_TYPE:$id:$key',
      );
      if ({'width', 'minWidth', 'maxWidth'}.contains(key) && v is String) {
        _require(
          RegExp(r'^(?:100|[0-9]{1,2})(?:\.[0-9]+)?%$').hasMatch(v),
          'STYLE_PERCENT:$key',
        );
        final p = double.parse(v.substring(0, v.length - 1));
        _require(p > 0 && p <= 100, 'STYLE_PERCENT:$key');
      } else if (_numeric.contains(key)) {
        _require(v is num && v.isFinite && v >= 0, 'STYLE_NUMERIC:$key');
        if ({'width', 'height', 'fontSize', 'lineHeight'}.contains(key))
          _require(v > 0, 'STYLE_POSITIVE:$key');
      } else if (_colors.contains(key)) {
        _require(color(v), 'STYLE_COLOR:$key');
      } else {
        _require(_enums[key]!.contains(v), 'STYLE_ENUM:$key');
      }
    }
    final children = (n['children'] ?? []) as List;
    _require(
      {'row', 'column', 'button'}.contains(k)
          ? children.isNotEmpty
          : children.isEmpty,
      'CHILDREN:$id',
    );
    if (k == 'button')
      _require({'row', 'column'}.contains(n['layout']), 'BUTTON_LAYOUT');
    if (k == 'text')
      _require(n['text'] is String && (n['text'] as String).isNotEmpty, 'TEXT');
    if (k == 'text' || k == 'input') {
      _require(
        s.containsKey('fontSize') &&
            s.containsKey('lineHeight') &&
            color(s['color']),
        'TYPOGRAPHY_REQUIRED',
      );
      _require(_num(s['lineHeight']) >= _num(s['fontSize']), 'LINE_HEIGHT');
    }
    if (k == 'icon') _require(_icons.containsKey(n['icon']), 'ICON');
    if (k == 'input') {
      _require(
        (n['value'] ?? '') is String && (n['placeholder'] ?? '') is String,
        'INPUT_TEXT',
      );
      _require(
        {
          'default',
          'phone-pad',
          'numeric',
          'email-address',
        }.contains(n['keyboardType'] ?? 'default'),
        'KEYBOARD',
      );
      if (n.containsKey('placeholderColor'))
        _require(color(n['placeholderColor']), 'PLACEHOLDER_COLOR');
    }
    for (final key in ['checked', 'disabled', 'secureTextEntry']) {
      if (n.containsKey(key)) _require(n[key] is bool, 'BOOLEAN:$key');
    }
    if (n.containsKey('action'))
      _require(
        n['action'] is String &&
            RegExp(r'^[A-Za-z][A-Za-z0-9_.-]{0,60}$').hasMatch(n['action']),
        'ACTION_ID',
      );
    for (final c in children) {
      node(_map(c), depth + 1);
    }
  }

  for (final c in components) {
    node(_map(c['root']), 0);
  }
  final seen = <String>{};
  final topology = _map(dsl['topology']);
  List<double> box(dynamic x) {
    final b = (x as List).map(_num).toList();
    _require(
      b.length == 4 &&
          b.every((x) => x.isFinite) &&
          b[0] >= 0 &&
          b[1] >= 0 &&
          b[2] > b[0] &&
          b[3] > b[1] &&
          b[2] <= _num(canvas[0]) &&
          b[3] <= _num(canvas[1]),
      'SOURCE_BOUNDS',
    );
    return b;
  }

  void tree(_Map n, [List<double>? parent]) {
    final b = box(n['box']);
    if (parent != null)
      _require(
        b[0] >= parent[0] &&
            b[1] >= parent[1] &&
            b[2] <= parent[2] &&
            b[3] <= parent[3],
        'TREE_PARENT_BOUNDS',
      );
    if (n['kind'] == 'group') {
      final id = n['id'];
      _require(groups.containsKey(id) && seen.add(id), 'TREE_GROUP_ID');
      final gb = box(groups[id]!['box']);
      final core = box(groups[id]!['core_box']);
      for (int i = 0; i < 4; i++) {
        _require(gb[i] == b[i], 'TREE_GEOMETRY_MISMATCH');
      }
      _require(
        core[0] >= b[0] - 1e-5 &&
            core[1] >= b[1] - 1e-5 &&
            core[2] <= b[2] + 1e-5 &&
            core[3] <= b[3] + 1e-5,
        'CORE_NOT_CONTAINED',
      );
    } else {
      _require({'row', 'column'}.contains(n['kind']), 'TREE_KIND');
      final axis = n['kind'] == 'row' ? 0 : 1;
      final children = n['children'] as List;
      _require(children.length > 1, 'TREE_CHILDREN');
      double end = b[axis];
      for (final raw in children) {
        final c = _map(raw);
        final cb = box(c['box']);
        _require(cb[axis] >= end - 1e-8, 'FLOW_SIBLING_OVERLAP');
        end = cb[axis + 2];
        tree(c, b);
      }
    }
  }

  tree(_map(topology['flow']));
  final declared = <String>{};
  String pair(String a, String b) {
    final p = [a, b]..sort();
    return p.join('\u0000');
  }

  for (final raw in topology['layers'] as List) {
    final l = _map(raw);
    final n = _map(l['node']);
    _require(
      {'occluding', 'non_occluding'}.contains(l['relation']) &&
          l['source_review_sha256'] is String &&
          (l['source_review_sha256'] as String).isNotEmpty,
      'UNREVIEWED_OVERLAY',
    );
    final targets = l['targets'] as List;
    _require(targets.isNotEmpty, 'LAYER_TARGETS');
    for (final target in targets) {
      _require(groups.containsKey(target) && target != n['id'], 'LAYER_TARGET');
      declared.add(pair(n['id'], target));
    }
    tree(n);
  }
  _require(seen.length == groups.length, 'TREE_COVERAGE');
  for (int i = 0; i < components.length; i++) {
    for (int j = i + 1; j < components.length; j++) {
      final a = components[i], b = components[j];
      final x = box(a['box']), y = box(b['box']);
      if (math.min(x[2], y[2]) - math.max(x[0], y[0]) > 1e-7 &&
          math.min(x[3], y[3]) - math.max(x[1], y[1]) > 1e-7)
        _require(
          declared.contains(pair(a['id'], b['id'])),
          'UNDECLARED_OWNERSHIP_OVERLAP',
        );
    }
  }
}

/// Persistent keys belong to ONE mounted screen. Call measureDsl after a frame.
Widget buildDsl(
  _Map dsl, {
  DslAction? onAction,
  DslInput? onInput,
  Map<String, GlobalKey>? traceKeys,
}) {
  validateDsl(dsl);
  return _DslScreen(
    dsl: dsl,
    onAction: onAction,
    onInput: onInput,
    traceKeys: traceKeys,
  );
}

Map<String, Map<String, double>> measureDsl(Map<String, GlobalKey> keys) {
  final root = keys['uniform-viewport']?.currentContext?.findRenderObject();
  final origin = root is RenderBox && root.hasSize
      ? root.localToGlobal(Offset.zero)
      : Offset.zero;
  final result = <String, Map<String, double>>{};
  for (final e in keys.entries) {
    final box = e.value.currentContext?.findRenderObject();
    if (box is RenderBox && box.hasSize && box.attached) {
      final p = box.localToGlobal(Offset.zero) - origin;
      result[e.key] = {
        'x': p.dx,
        'y': p.dy,
        'width': box.size.width,
        'height': box.size.height,
      };
    }
  }
  return result;
}

class _DslScreen extends StatefulWidget {
  const _DslScreen({
    required this.dsl,
    this.onAction,
    this.onInput,
    this.traceKeys,
  });
  final _Map dsl;
  final DslAction? onAction;
  final DslInput? onInput;
  final Map<String, GlobalKey>? traceKeys;
  @override
  State<_DslScreen> createState() => _DslScreenState();
}

class _DslScreenState extends State<_DslScreen> {
  final _keys = <String, GlobalKey>{};
  GlobalKey keyFor(String id) => (widget.traceKeys ?? _keys).putIfAbsent(
    id,
    () => GlobalKey(debugLabel: id),
  );
  Widget node(_Map n) {
    final kind = n['kind'] as String;
    final s = _style(n);
    final children = (n['children'] as List? ?? []).map(_map).toList();
    Widget result;
    if (kind == 'text' || kind == 'icon') {
      final ts = _textStyle(s, icon: kind == 'icon');
      final text = kind == 'text'
          ? n['text'] as String
          : String.fromCharCode(_icons[n['icon']]!.codePoint);
      result = _FlexBox(
        style: s,
        leaf: true,
        childStyles: const [{}],
        children: [
          Text(
            text,
            style: ts,
            textAlign: _align(s),
            softWrap: true,
            overflow: TextOverflow.visible,
            textScaler: TextScaler.noScaling,
            textHeightBehavior: const TextHeightBehavior(
              leadingDistribution: TextLeadingDistribution.even,
            ),
          ),
        ],
      );
    } else if (kind == 'input') {
      result = _FlexBox(
        style: s,
        leaf: true,
        input: true,
        childStyles: const [{}],
        children: [_DslInput(node: n, onInput: widget.onInput)],
      );
    } else if (kind == 'checkbox') {
      result = _FlexBox(
        style: s,
        childStyles: n['checked'] == true ? const [{}] : const [],
        children: n['checked'] == true
            ? [
                Text(
                  '✓',
                  style: TextStyle(
                    fontSize: 10,
                    height: 1.2,
                    color: _color(s['color'], const Color(0xff444444)),
                  ),
                  textScaler: TextScaler.noScaling,
                ),
              ]
            : const [],
      );
    } else {
      result = _FlexBox(
        style: s,
        row: kind == 'row' || (kind == 'button' && n['layout'] == 'row'),
        childStyles: children.map(_style).toList(),
        children: children.map(node).toList(),
      );
    }
    if (kind == 'button' || kind == 'checkbox') {
      final enabled = n['disabled'] != true;
      final action = () =>
          widget.onAction?.call((n['action'] ?? n['id']) as String);
      result = Semantics(
        button: kind == 'button',
        checked: kind == 'checkbox' ? n['checked'] == true : null,
        enabled: enabled,
        onTap: enabled ? action : null,
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          excludeFromSemantics: true,
          onTap: enabled ? action : null,
          child: result,
        ),
      );
    }
    return KeyedSubtree(key: keyFor(n['id']), child: result);
  }

  Widget topology(_Map t, Map<String, _Map> groups) {
    final b = (t['box'] as List).map(_num).toList();
    if (t['kind'] == 'group') {
      final root = _map(groups[t['id']]!['root']);
      return KeyedSubtree(
        key: keyFor(t['id']),
        child: _FlexBox(
          style: const {},
          childStyles: [_style(root)],
          children: [node(root)],
        ),
      );
    }
    final row = t['kind'] == 'row';
    final axis = row ? 0 : 1;
    final children = (t['children'] as List).map(_map).toList();
    double end = b[axis];
    final styles = <_Map>[];
    for (final c in children) {
      final cb = (c['box'] as List).map(_num).toList();
      styles.add({
        'width': cb[2] - cb[0],
        'height': cb[3] - cb[1],
        row ? 'marginLeft' : 'marginTop': cb[axis] - end,
        row ? 'marginTop' : 'marginLeft': cb[1 - axis] - b[1 - axis],
      });
      end = cb[axis + 2];
    }
    return _FlexBox(
      style: const {},
      row: row,
      childStyles: styles,
      children: children.map((c) => topology(c, groups)).toList(),
    );
  }

  @override
  Widget build(BuildContext context) {
    final d = widget.dsl;
    final cs = d['canvas'] as List;
    final bg = _map(d['background']);
    final t = _map(d['topology']);
    final groups = {
      for (final c in (d['components'] as List).map(_map)) c['id'] as String: c,
    };
    final flow = _map(t['flow']);
    final fb = (flow['box'] as List).map(_num).toList();
    final layers = <Widget>[
      // Flow uses its own source frame; internal group placement stays flex.
      Align(
        alignment: Alignment.topLeft,
        child: Padding(
          padding: EdgeInsets.only(left: fb[0], top: fb[1]),
          child: SizedBox(
            width: fb[2] - fb[0],
            height: fb[3] - fb[1],
            child: topology(flow, groups),
          ),
        ),
      ),
    ];
    for (final raw in t['layers'] as List) {
      final n = _map(raw['node']);
      final b = (n['box'] as List).map(_num).toList();
      layers.add(
        Positioned(
          left: b[0],
          top: b[1],
          width: b[2] - b[0],
          height: b[3] - b[1],
          child: topology(n, groups),
        ),
      );
    }
    final gr = bg['gradient'] == null ? null : _map(bg['gradient']);
    return SizedBox(
      key: keyFor('uniform-viewport'),
      width: _num(cs[0]),
      height: _num(cs[1]),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: _color(bg['color']),
          gradient: gr == null
              ? null
              : LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: (gr['colors'] as List).map((x) => _color(x)).toList(),
                  stops: (gr['locations'] as List).map(_num).toList(),
                ),
        ),
        child: Stack(
          clipBehavior: Clip.none,
          fit: StackFit.expand,
          children: layers,
        ),
      ),
    );
  }
}

_Map _style(_Map n) => {
  if (n['kind'] == 'checkbox') ...{
    'width': 14,
    'height': 14,
    'borderWidth': 1,
    'borderRadius': 7,
    'borderColor': '#888888',
    'alignItems': 'center',
    'justifyContent': 'center',
  },
  '_kind': n['kind'],
  ..._map(n['style'] ?? {}),
};
TextAlign _align(_Map s) => s['textAlign'] == 'center'
    ? TextAlign.center
    : s['textAlign'] == 'right'
    ? TextAlign.right
    : TextAlign.left;
TextStyle _textStyle(_Map s, {bool icon = false}) {
  final fs = _num(s['fontSize'], icon ? 20 : 14);
  final weight = s['fontWeight'];
  final wi = weight == 'bold'
      ? 700
      : weight == 'normal' || weight == null
      ? 400
      : int.parse(weight);
  return TextStyle(
    inherit: false,
    textBaseline: TextBaseline.alphabetic,
    fontSize: fs,
    height: s['lineHeight'] == null ? null : _num(s['lineHeight']) / fs,
    color: _color(s['color'], const Color(0xff222222)),
    fontWeight: FontWeight.values[wi ~/ 100 - 1],
    fontFamily: icon
        ? 'MaterialIcons'
        : s['fontFamily'] == 'system'
        ? null
        : s['fontFamily'] as String?,
    decoration: s['textDecorationLine'] == 'underline'
        ? TextDecoration.underline
        : TextDecoration.none,
    leadingDistribution: TextLeadingDistribution.even,
  );
}

class _DslInput extends StatefulWidget {
  const _DslInput({required this.node, this.onInput});
  final _Map node;
  final DslInput? onInput;
  @override
  State<_DslInput> createState() => _DslInputState();
}

class _DslInputState extends State<_DslInput> {
  late final controller = TextEditingController(
    text: widget.node['value'] as String? ?? '',
  );
  @override
  void didUpdateWidget(covariant _DslInput old) {
    super.didUpdateWidget(old);
    if (old.node['value'] != widget.node['value']) {
      final text = widget.node['value'] as String? ?? '';
      controller.value = TextEditingValue(
        text: text,
        selection: TextSelection.collapsed(offset: text.length),
      );
    }
  }

  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final n = widget.node;
    final s = _map(n['style']);
    final ts = _textStyle(s);
    return Material(
      type: MaterialType.transparency,
      child: TextField(
        controller: controller,
        enabled: n['disabled'] != true,
        style: ts,
        strutStyle: StrutStyle(fontSize: ts.fontSize, height: ts.height),
        textAlign: _align(s),
        keyboardType:
            const {
              'phone-pad': TextInputType.phone,
              'numeric': TextInputType.number,
              'email-address': TextInputType.emailAddress,
            }[n['keyboardType']] ??
            TextInputType.text,
        obscureText: n['secureTextEntry'] == true,
        enableSuggestions: n['secureTextEntry'] != true,
        autocorrect: n['secureTextEntry'] != true,
        onChanged: (value) => widget.onInput?.call(n['id'], value),
        maxLines: 1,
        decoration: InputDecoration(
          isDense: true,
          isCollapsed: true,
          contentPadding: EdgeInsets.zero,
          border: InputBorder.none,
          enabledBorder: InputBorder.none,
          disabledBorder: InputBorder.none,
          focusedBorder: InputBorder.none,
          hintText: n['placeholder'] as String? ?? '',
          hintStyle: ts.copyWith(
            color: _color(n['placeholderColor'] ?? s['color']),
          ),
          hintMaxLines: 1,
        ),
      ),
    );
  }
}

// A shared flex box is necessary: Flutter Flex has integer weights, no wrap,
// and does not implement the DSL's per-item text shrinking or percentage widths.
// Positions below are computed from flow, margins and flex, never leaf boxes.
class _Data extends ContainerBoxParentData<RenderBox> {}

class _FlexBox extends MultiChildRenderObjectWidget {
  const _FlexBox({
    required this.style,
    required this.childStyles,
    required super.children,
    this.row = false,
    this.leaf = false,
    this.input = false,
  });
  final _Map style;
  final List<_Map> childStyles;
  final bool row, leaf, input;
  @override
  _RenderFlexBox createRenderObject(BuildContext context) =>
      _RenderFlexBox(style, childStyles, row, leaf, input);
  @override
  void updateRenderObject(BuildContext context, _RenderFlexBox renderObject) {
    renderObject.update(style, childStyles, row, leaf, input);
  }
}

class _RenderFlexBox extends RenderBox
    with
        ContainerRenderObjectMixin<RenderBox, _Data>,
        RenderBoxContainerDefaultsMixin<RenderBox, _Data> {
  _RenderFlexBox(this.s, this.styles, this.row, this.leaf, this.input);
  _Map s;
  List<_Map> styles;
  bool row, leaf, input;
  void update(_Map next, List<_Map> children, bool r, bool l, bool i) {
    s = next;
    styles = children;
    row = r;
    leaf = l;
    input = i;
    markNeedsLayout();
    markNeedsPaint();
  }

  @override
  void setupParentData(RenderBox child) {
    if (child.parentData is! _Data) child.parentData = _Data();
  }

  EdgeInsets get inset {
    final b = _num(s['borderWidth']);
    final p = _num(s['padding']);
    return EdgeInsets.fromLTRB(
      _num(s['paddingLeft'], p) + b,
      _num(s['paddingTop'], p) + b,
      _num(s['paddingRight'], p) + b,
      _num(s['paddingBottom'], p) + _num(s['borderBottomWidth'], b),
    );
  }

  EdgeInsets margins(_Map x) => EdgeInsets.fromLTRB(
    _num(x['marginLeft']),
    _num(x['marginTop']),
    _num(x['marginRight']),
    _num(x['marginBottom']),
  );
  double main(Size x) => row ? x.width : x.height;
  double cross(Size x) => row ? x.height : x.width;
  double mMain(EdgeInsets x) => row ? x.horizontal : x.vertical;
  double mCross(EdgeInsets x) => row ? x.vertical : x.horizontal;
  double floorMain(_Map x, double width) {
    final b = _num(x['borderWidth']), p = _num(x['padding']);
    return row
        ? math.max(
            _length(x['minWidth'], width) ?? 0,
            _num(x['paddingLeft'], p) + _num(x['paddingRight'], p) + b * 2,
          )
        : math.max(
            _num(x['minHeight']),
            _num(x['paddingTop'], p) +
                _num(x['paddingBottom'], p) +
                b +
                _num(x['borderBottomWidth'], b),
          );
  }

  BoxConstraints childConstraints(
    _Map x,
    double width,
    double height, {
    double? forcedMain,
    double? forcedCross,
    bool natural = false,
  }) {
    double? w = _length(x['width'], width), h = _length(x['height'], height);
    final minW = _length(x['minWidth'], width) ?? 0.0,
        maxW = math.max(minW, _length(x['maxWidth'], width) ?? double.infinity);
    final minH = _num(x['minHeight']);
    if (forcedMain != null) {
      if (row) {
        w = forcedMain;
      } else {
        h = forcedMain;
      }
    }
    if (forcedCross != null) {
      if (row) {
        h = forcedCross;
      } else {
        w = forcedCross;
      }
    }
    final margin = margins(x);
    final widthLimit = natural && row && x['_kind'] == 'text'
        ? double.infinity
        : math.max(0.0, width - margin.horizontal);
    final actualW = w == null ? null : math.max(minW, math.min(maxW, w));
    final actualH = h == null ? null : math.max(minH, h);
    return BoxConstraints(
      minWidth: actualW ?? minW,
      maxWidth: actualW ?? math.max(minW, math.min(maxW, widthLimit)),
      minHeight: actualH ?? minH,
      maxHeight: actualH ?? double.infinity,
    );
  }

  @override
  void performLayout() {
    final pad = inset;
    final width = math.max(0.0, constraints.maxWidth - pad.horizontal);
    final height = math.max(0.0, constraints.maxHeight - pad.vertical);
    final boxes = <RenderBox>[];
    RenderBox? c = firstChild;
    while (c != null) {
      boxes.add(c);
      c = (c.parentData! as _Data).nextSibling;
    }
    if (leaf) {
      final child = boxes.single;
      // HTML/RN-Web input defaults to an approximately twenty-column field.
      // Flex and explicit widths override this backend-dependent intrinsic size.
      final inputWidth = constraints.hasTightWidth
          ? width
          : math.min(width, _num(s['fontSize'], 14) * 12);
      final cc = input
          ? BoxConstraints.tightFor(
              width: inputWidth.isFinite ? inputWidth : 168,
            )
          : BoxConstraints(maxWidth: width);
      child.layout(cc, parentUsesSize: true);
      size = constraints.constrain(
        Size(
          child.size.width + pad.horizontal,
          child.size.height + pad.vertical,
        ),
      );
      (child.parentData! as _Data).offset = Offset(pad.left, pad.top);
      return;
    }
    final limit = row ? width : height;
    final crossLimit = row ? height : width;
    final gap = _num(s['gap']);
    final lines = <List<int>>[[]];
    final bases = <double>[];
    double used = 0;
    for (int i = 0; i < boxes.length; i++) {
      final st = styles[i];
      final flex = _num(st['flex']);
      // A positive flex has zero basis; natural measurement still supplies cross size.
      boxes[i].layout(
        childConstraints(st, width, height, natural: true),
        parentUsesSize: true,
      );
      final basis = flex > 0 && limit.isFinite
          ? floorMain({...st, 'minWidth': 0, 'minHeight': 0}, width)
          : main(boxes[i].size);
      bases.add(basis);
      final outer = math.max(basis, floorMain(st, width)) + mMain(margins(st));
      if (s['flexWrap'] == 'wrap' &&
          limit.isFinite &&
          lines.last.isNotEmpty &&
          used + gap + outer > limit + 1e-8) {
        lines.add([]);
        used = 0;
      }
      if (lines.last.isNotEmpty) used += gap;
      lines.last.add(i);
      used += outer;
    }
    final lineCross = <double>[];
    final lineMain = <double>[];
    for (final line in lines) {
      final targets = {for (final i in line) i: bases[i]};
      final spacing =
          gap * math.max(0, line.length - 1) +
          line.fold<double>(0, (v, i) => v + mMain(margins(styles[i])));
      if (limit.isFinite) {
        final originalFree =
            limit - spacing - line.fold<double>(0, (v, i) => v + bases[i]);
        final grow = originalFree > 0;
        final active = line
            .where(
              (i) => grow
                  ? _num(styles[i]['flex']) > 0
                  : (styles[i]['flex'] == null &&
                            styles[i]['_kind'] == 'text') ||
                        _num(styles[i]['flex']) > 0,
            )
            .toSet();
        // Freeze children at their limits and redistribute the remaining space.
        for (int pass = 0; pass <= line.length && active.isNotEmpty; pass++) {
          var free =
              limit -
              spacing -
              line.fold<double>(
                0,
                (v, i) => v + (active.contains(i) ? bases[i] : targets[i]!),
              );
          final weight = active.fold<double>(
            0,
            (v, i) => v + (grow ? _num(styles[i]['flex']) : bases[i]),
          );
          if (weight <= 0) break;
          if (grow && weight < 1) free = math.min(free, originalFree * weight);
          final frozen = <int>{};
          for (final i in active) {
            final st = styles[i];
            final delta = free * (grow ? _num(st['flex']) : bases[i]) / weight;
            final candidate = bases[i] + delta;
            final min = floorMain(st, width);
            final max = row
                ? math.max(
                    min,
                    _length(st['maxWidth'], width) ?? double.infinity,
                  )
                : double.infinity;
            final clamped = candidate.clamp(min, max).toDouble();
            targets[i] = clamped;
            if ((candidate - clamped).abs() > 1e-8) frozen.add(i);
          }
          if (frozen.isEmpty) break;
          active.removeAll(frozen);
        }
      }
      double lc = 0, lm = spacing;
      for (final i in line) {
        boxes[i].layout(
          childConstraints(styles[i], width, height, forcedMain: targets[i]),
          parentUsesSize: true,
        );
        lc = math.max(lc, cross(boxes[i].size) + mCross(margins(styles[i])));
        lm += main(boxes[i].size);
      }
      if (lines.length == 1 &&
          crossLimit.isFinite &&
          (row ? constraints.hasTightHeight : constraints.hasTightWidth))
        lc = crossLimit;
      lineCross.add(lc);
      lineMain.add(lm);
    }
    final naturalMain = lineMain.fold<double>(0, math.max);
    final naturalCross =
        lineCross.fold<double>(0, (a, b) => a + b) +
        gap * math.max(0, lines.length - 1);
    size = constraints.constrain(
      row
          ? Size(naturalMain + pad.horizontal, naturalCross + pad.vertical)
          : Size(naturalCross + pad.horizontal, naturalMain + pad.vertical),
    );
    final actualMain = row
        ? size.width - pad.horizontal
        : size.height - pad.vertical;
    double crossCursor = 0;
    for (int l = 0; l < lines.length; l++) {
      final line = lines[l];
      final free = math.max(0.0, actualMain - lineMain[l]);
      double lead = 0, between = gap;
      switch (s['justifyContent']) {
        case 'center':
          lead = free / 2;
        case 'flex-end':
          lead = free;
        case 'space-between':
          if (line.length > 1) between += free / (line.length - 1);
        case 'space-around':
          if (line.isNotEmpty) {
            between += free / line.length;
            lead = free / line.length / 2;
          }
      }
      double cursor = lead;
      for (final i in line) {
        final st = styles[i];
        final margin = margins(st);
        final align = st['alignSelf'] ?? s['alignItems'] ?? 'stretch';
        final specifiedCross = st[row ? 'height' : 'width'] != null;
        if (align == 'stretch' && !specifiedCross) {
          boxes[i].layout(
            childConstraints(
              st,
              width,
              height,
              forcedMain: main(boxes[i].size),
              forcedCross: math.max(0, lineCross[l] - mCross(margin)),
            ),
            parentUsesSize: true,
          );
        }
        final remaining = lineCross[l] - mCross(margin) - cross(boxes[i].size);
        final shift = align == 'center'
            ? remaining / 2
            : align == 'flex-end'
            ? remaining
            : 0.0;
        cursor += row ? margin.left : margin.top;
        final cp = crossCursor + (row ? margin.top : margin.left) + shift;
        (boxes[i].parentData! as _Data).offset = Offset(
          pad.left + (row ? cursor : cp),
          pad.top + (row ? cp : cursor),
        );
        cursor +=
            main(boxes[i].size) +
            (row ? margin.right : margin.bottom) +
            between;
      }
      crossCursor += lineCross[l] + gap;
    }
  }

  @override
  void paint(PaintingContext context, Offset offset) {
    final rect = offset & size;
    final radius = Radius.circular(_num(s['borderRadius']));
    final outer = RRect.fromRectAndRadius(rect, radius);
    if (s.containsKey('backgroundColor'))
      context.canvas.drawRRect(
        outer,
        Paint()..color = _color(s['backgroundColor']),
      );
    final b = _num(s['borderWidth']), bottom = _num(s['borderBottomWidth'], b);
    if (b > 0 || bottom > 0) {
      final inner = RRect.fromRectAndCorners(
        Rect.fromLTRB(
          rect.left + b,
          rect.top + b,
          math.max(rect.left + b, rect.right - b),
          math.max(rect.top + b, rect.bottom - bottom),
        ),
        topLeft: Radius.circular(math.max(0, radius.x - b)),
        topRight: Radius.circular(math.max(0, radius.x - b)),
        bottomLeft: Radius.circular(
          math.max(0, radius.x - math.max(b, bottom)),
        ),
        bottomRight: Radius.circular(
          math.max(0, radius.x - math.max(b, bottom)),
        ),
      );
      final ring = Path()
        ..fillType = PathFillType.evenOdd
        ..addRRect(outer)
        ..addRRect(inner);
      context.canvas.drawPath(
        ring,
        Paint()..color = _color(s['borderColor'], Colors.black),
      );
      if (s.containsKey('borderBottomColor') && bottom > 0) {
        context.canvas.save();
        context.canvas.clipRect(
          Rect.fromLTRB(
            rect.left,
            rect.bottom - bottom,
            rect.right,
            rect.bottom,
          ),
        );
        context.canvas.drawPath(
          ring,
          Paint()..color = _color(s['borderBottomColor']),
        );
        context.canvas.restore();
      }
    }
    defaultPaint(context, offset);
  }

  @override
  bool hitTestChildren(BoxHitTestResult result, {required Offset position}) =>
      defaultHitTestChildren(result, position: position);
  @override
  void applyPaintTransform(RenderBox child, Matrix4 transform) {
    final data = child.parentData! as _Data;
    transform.translateByDouble(data.offset.dx, data.offset.dy, 0, 1);
  }
}
