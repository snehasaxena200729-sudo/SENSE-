import 'dart:convert';

import 'demo_plan.dart';
import 'floor_plan.dart';
import 'home_model.dart';

/// The invented flat every visitor starts with.
final Json _plan =
    jsonDecode(demoPlanJson) as Json;

final _recent = <String, HomeModel>{};

/// The home with a saved layout (JSON) or as first drawn. The dashboard asks several times
/// a second and the answer only depends on the layout, so the last few are kept.
HomeModel homeWith(String? layout) {
  final key = layout ?? '';
  final known = _recent.remove(key);
  final model =
      known ??
      HomeModel.load(_plan, layout == null ? null : jsonDecode(layout) as Json);
  _recent[key] = model;
  if (_recent.length > 40) _recent.remove(_recent.keys.first);
  return model;
}
