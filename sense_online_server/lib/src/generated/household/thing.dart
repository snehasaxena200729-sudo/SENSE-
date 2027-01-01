/* AUTOMATICALLY GENERATED CODE DO NOT MODIFY */
/*   To generate run: "serverpod generate"    */

// ignore_for_file: implementation_imports
// ignore_for_file: library_private_types_in_public_api
// ignore_for_file: non_constant_identifier_names
// ignore_for_file: public_member_api_docs
// ignore_for_file: type_literal_in_constant_pattern
// ignore_for_file: use_super_parameters
// ignore_for_file: invalid_use_of_internal_member
// ignore_for_file: dead_code, unnecessary_null_comparison

// ignore_for_file: no_leading_underscores_for_library_prefixes
import 'dart:async' as _ida;
import 'package:sense_online_server/src/generated/protocol.dart' as _itpiqesk;
import 'package:serverpod/serverpod.dart' as _is;
import '../household/household.dart' as _iyyunadd;

/// Something SENSE remembers, with the place it was last seen.
abstract class Thing implements _is.TableRow<int?>, _is.ProtocolSerialization {
  Thing._({
    this.id,
    required this.householdId,
    this.household,
    required this.name,
    required this.zone,
    this.distFeet,
    required this.room,
    required this.lastSeenAt,
    bool? moved,
    this.ownKind,
  }) : moved = moved ?? false;

  factory Thing({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required String name,
    required String zone,
    double? distFeet,
    required String room,
    required DateTime lastSeenAt,
    bool? moved,
    String? ownKind,
  }) = _ThingImpl;

  factory Thing.fromJson(Map<String, dynamic> jsonSerialization) {
    return Thing(
      id: jsonSerialization['id'] as int?,
      householdId: jsonSerialization['householdId'] as int,
      household: jsonSerialization['household'] == null
          ? null
          : _itpiqesk.Protocol().deserialize<_iyyunadd.Household>(
              jsonSerialization['household'],
            ),
      name: jsonSerialization['name'] as String,
      zone: jsonSerialization['zone'] as String,
      distFeet: (jsonSerialization['distFeet'] as num?)?.toDouble(),
      room: jsonSerialization['room'] as String,
      lastSeenAt: _is.DateTimeJsonExtension.fromJson(
        jsonSerialization['lastSeenAt'],
      ),
      moved: jsonSerialization['moved'] == null
          ? null
          : _is.BoolJsonExtension.fromJson(jsonSerialization['moved']),
      ownKind: jsonSerialization['ownKind'] as String?,
    );
  }

  static final t = ThingTable();

  static const db = ThingRepository._();

  @override
  int? id;

  int householdId;

  _iyyunadd.Household? household;

  String name;

  String zone;

  double? distFeet;

  String room;

  DateTime lastSeenAt;

  bool moved;

  /// What it is, for the person's own things ("bottle"). Null for the rest.
  String? ownKind;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [Thing]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  Thing copyWith({
    int? id,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedThing$household(),
    String? name,
    String? zone,
    double? distFeet,
    String? room,
    DateTime? lastSeenAt,
    bool? moved,
    String? ownKind,
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'Thing',
      if (id != null) 'id': id,
      'householdId': householdId,
      if (household != null) 'household': household?.toJson(),
      'name': name,
      'zone': zone,
      if (distFeet != null) 'distFeet': distFeet,
      'room': room,
      'lastSeenAt': lastSeenAt.toJson(),
      'moved': moved,
      if (ownKind != null) 'ownKind': ownKind,
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static ThingInclude include({_iyyunadd.HouseholdInclude? household}) {
    return ThingInclude._(household: household);
  }

  static ThingIncludeList includeList({
    _is.WhereExpressionBuilder<ThingTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    ThingInclude? include,
  }) {
    return ThingIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _UndefinedThing$household extends _is.UndefinedSentinel
    implements _iyyunadd.Household {
  const _UndefinedThing$household();
}

class _ThingImpl extends Thing {
  _ThingImpl({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required String name,
    required String zone,
    double? distFeet,
    required String room,
    required DateTime lastSeenAt,
    bool? moved,
    String? ownKind,
  }) : super._(
         id: id,
         householdId: householdId,
         household: household,
         name: name,
         zone: zone,
         distFeet: distFeet,
         room: room,
         lastSeenAt: lastSeenAt,
         moved: moved,
         ownKind: ownKind,
       );

  /// Returns a shallow copy of this [Thing]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  Thing copyWith({
    Object? id = _Undefined,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedThing$household(),
    String? name,
    String? zone,
    Object? distFeet = _Undefined,
    String? room,
    DateTime? lastSeenAt,
    bool? moved,
    Object? ownKind = _Undefined,
  }) {
    return Thing(
      id: id is int? ? id : this.id,
      householdId: householdId ?? this.householdId,
      household: household is _is.UndefinedSentinel
          ? this.household?.copyWith()
          : household,
      name: name ?? this.name,
      zone: zone ?? this.zone,
      distFeet: distFeet is double? ? distFeet : this.distFeet,
      room: room ?? this.room,
      lastSeenAt: lastSeenAt ?? this.lastSeenAt,
      moved: moved ?? this.moved,
      ownKind: ownKind is String? ? ownKind : this.ownKind,
    );
  }
}

class ThingUpdateTable extends _is.UpdateTable<ThingTable> {
  ThingUpdateTable(super.table);

  _is.ColumnValue<int, int> householdId(int value) => _is.ColumnValue(
    table.householdId,
    value,
  );

  _is.ColumnValue<String, String> name(String value) => _is.ColumnValue(
    table.name,
    value,
  );

  _is.ColumnValue<String, String> zone(String value) => _is.ColumnValue(
    table.zone,
    value,
  );

  _is.ColumnValue<double, double> distFeet(double? value) => _is.ColumnValue(
    table.distFeet,
    value,
  );

  _is.ColumnValue<String, String> room(String value) => _is.ColumnValue(
    table.room,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> lastSeenAt(DateTime value) =>
      _is.ColumnValue(
        table.lastSeenAt,
        value,
      );

  _is.ColumnValue<bool, bool> moved(bool value) => _is.ColumnValue(
    table.moved,
    value,
  );

  _is.ColumnValue<String, String> ownKind(String? value) => _is.ColumnValue(
    table.ownKind,
    value,
  );
}

class ThingTable extends _is.Table<int?> {
  ThingTable({super.tableRelation}) : super(tableName: 'thing') {
    updateTable = ThingUpdateTable(this);
    householdId = _is.ColumnInt(
      'householdId',
      this,
    );
    name = _is.ColumnString(
      'name',
      this,
    );
    zone = _is.ColumnString(
      'zone',
      this,
    );
    distFeet = _is.ColumnDouble(
      'distFeet',
      this,
    );
    room = _is.ColumnString(
      'room',
      this,
    );
    lastSeenAt = _is.ColumnDateTime(
      'lastSeenAt',
      this,
    );
    moved = _is.ColumnBool(
      'moved',
      this,
      hasDefault: true,
    );
    ownKind = _is.ColumnString(
      'ownKind',
      this,
    );
  }

  late final ThingUpdateTable updateTable;

  late final _is.ColumnInt householdId;

  _iyyunadd.HouseholdTable? _household;

  late final _is.ColumnString name;

  late final _is.ColumnString zone;

  late final _is.ColumnDouble distFeet;

  late final _is.ColumnString room;

  late final _is.ColumnDateTime lastSeenAt;

  late final _is.ColumnBool moved;

  /// What it is, for the person's own things ("bottle"). Null for the rest.
  late final _is.ColumnString ownKind;

  _iyyunadd.HouseholdTable get household {
    if (_household != null) return _household!;
    _household = _is.createRelationTable(
      relationFieldName: 'household',
      field: Thing.t.householdId,
      foreignField: _iyyunadd.Household.t.id,
      tableRelation: tableRelation,
      createTable: (foreignTableRelation) =>
          _iyyunadd.HouseholdTable(tableRelation: foreignTableRelation),
    );
    return _household!;
  }

  @override
  List<_is.Column> get columns => [
    id,
    householdId,
    name,
    zone,
    distFeet,
    room,
    lastSeenAt,
    moved,
    ownKind,
  ];

  @override
  _is.Table? getRelationTable(String relationField) {
    if (relationField == 'household') {
      return household;
    }
    return null;
  }
}

class ThingInclude extends _is.IncludeObject {
  ThingInclude._({_iyyunadd.HouseholdInclude? household}) {
    _household = household;
  }

  _iyyunadd.HouseholdInclude? _household;

  @override
  Map<String, _is.Include?> get includes => {'household': _household};

  @override
  _is.Table<int?> get table => Thing.t;
}

class ThingIncludeList extends _is.IncludeList {
  ThingIncludeList._({
    _is.WhereExpressionBuilder<ThingTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(Thing.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => Thing.t;
}

class ThingRepository {
  const ThingRepository._();

  final attachRow = const ThingAttachRowRepository._();

  /// Returns a list of [Thing]s matching the given query parameters.
  ///
  /// Use [where] to specify which items to include in the return value.
  /// If none is specified, all items will be returned.
  ///
  /// To specify the order of the items use [orderBy] or [orderByList]
  /// when sorting by multiple columns.
  ///
  /// The maximum number of items can be set by [limit]. If no limit is set,
  /// all items matching the query will be returned.
  ///
  /// [offset] defines how many items to skip, after which [limit] (or all)
  /// items are read from the database.
  ///
  /// ```dart
  /// var persons = await Persons.db.find(
  ///   session,
  ///   where: (t) => t.lastName.equals('Jones'),
  ///   orderBy: (t) => t.firstName,
  ///   limit: 100,
  /// );
  /// ```
  Future<List<Thing>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<ThingTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    _is.Transaction? transaction,
    ThingInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<Thing>(
      where: where?.call(Thing.t),
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [Thing]s matching the given query parameters every time the
  /// source tables are modified.
  ///
  /// Use [where] to specify which items to include in the return value.
  /// If none is specified, all items will be returned.
  ///
  /// To specify the order of the items use [orderBy] or [orderByList]
  /// when sorting by multiple columns.
  ///
  /// The maximum number of items can be set by [limit]. If no limit is set,
  /// all items matching the query will be returned.
  ///
  /// [offset] defines how many items to skip, after which [limit] (or all)
  /// items are read from the database.
  ///
  /// Use [throttle] to specify the minimum interval between queries. It can
  /// also be set to `null`, in which case the stream will only be throttled
  /// when its subscription is paused.
  ///
  /// Source tables are collected from the queried table, [where], [orderBy],
  /// [orderByList], and the [include] graph. [alsoTriggerOnTables] is added
  /// to that set. Pass [Table] instances such as `Thing.t`.
  ///
  /// Raw [Expression] SQL is not inspected. Tables referenced only in raw
  /// SQL must be passed via [alsoTriggerOnTables].
  ///
  /// The stream always reads committed state and never joins an ambient
  /// [Transaction]. Emissions for a write fire after that write commits.
  ///
  /// Currently only supported on SQLite. Calling this method on PostgreSQL
  /// throws an [UnsupportedError].
  ///
  /// ```dart
  /// var subscription = Persons.db.watch(
  ///   session,
  ///   where: (t) => t.lastName.equals('Jones'),
  ///   orderBy: (t) => t.firstName,
  ///   limit: 100,
  /// ).listen((persons) {
  ///   // Handle the latest matching rows.
  /// });
  /// ```
  _ida.Stream<List<Thing>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<ThingTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    ThingInclude? include,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<Thing>(
      where: where?.call(Thing.t),
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      limit: limit,
      offset: offset,
      include: include,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [Thing] matching the given query parameters.
  ///
  /// Use [where] to specify which items to include in the return value.
  /// If none is specified, all items will be returned.
  ///
  /// To specify the order use [orderBy] or [orderByList]
  /// when sorting by multiple columns.
  ///
  /// [offset] defines how many items to skip, after which the next one will be picked.
  ///
  /// ```dart
  /// var youngestPerson = await Persons.db.findFirstRow(
  ///   session,
  ///   where: (t) => t.lastName.equals('Jones'),
  ///   orderBy: (t) => t.age,
  /// );
  /// ```
  Future<Thing?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<ThingTable>? where,
    int? offset,
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    _is.Transaction? transaction,
    ThingInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<Thing>(
      where: where?.call(Thing.t),
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [Thing] by its [id] or null if no such row exists.
  Future<Thing?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    ThingInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<Thing>(
      id,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [Thing]s in the list and returns the inserted rows.
  ///
  /// The returned [Thing]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// insert, none of the rows will be inserted.
  ///
  /// If [ignoreConflicts] is set to `true`, rows that conflict with existing
  /// rows are silently skipped, and only the successfully inserted rows are
  /// returned.
  ///
  /// If [noReturn] is set to `true`, the inserted rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Thing>> insert(
    _is.DatabaseSession session,
    List<Thing> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<Thing>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [Thing] and returns the inserted row.
  ///
  /// The returned [Thing] will have its `id` field set.
  Future<Thing> insertRow(
    _is.DatabaseSession session,
    Thing row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<Thing>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [Thing]s in the list and returns the resulting rows.
  ///
  /// If a row conflicts on the given [conflictColumns], the existing row is
  /// updated with the new values. Otherwise, a new row is inserted.
  ///
  /// If [updateColumns] is provided, only those columns will be updated on
  /// conflict. If null, all non-conflict, non-id columns are updated.
  ///
  /// If [updateWhere] is provided, the update only applies to rows matching the
  /// given expression. Conflicting rows that don't match are skipped and not
  /// returned, so the resulting list may be shorter than [rows].
  ///
  /// The returned [Thing]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Thing>> upsert(
    _is.DatabaseSession session,
    List<Thing> rows, {
    required _is.ColumnSelections<ThingTable> conflictColumns,
    _is.ColumnSelections<ThingTable>? updateColumns,
    _is.WhereExpressionBuilder<ThingTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<Thing>(
      rows,
      conflictColumns: conflictColumns(Thing.t),
      updateColumns: updateColumns?.call(Thing.t),
      updateWhere: updateWhere?.call(Thing.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [Thing] and returns the resulting row.
  ///
  /// If the row conflicts on the given [conflictColumns], the existing row is
  /// updated. Otherwise, a new row is inserted.
  ///
  /// If [updateColumns] is provided, only those columns will be updated on
  /// conflict. If null, all non-conflict, non-id columns are updated.
  ///
  /// If [updateWhere] is provided, the update only applies when the existing
  /// row matches the expression. Returns `null` if no row was affected — for
  /// example when [updateWhere] does not match the conflicting row.
  ///
  /// The returned [Thing] will have its `id` field set.
  Future<Thing?> upsertRow(
    _is.DatabaseSession session,
    Thing row, {
    required _is.ColumnSelections<ThingTable> conflictColumns,
    _is.ColumnSelections<ThingTable>? updateColumns,
    _is.WhereExpressionBuilder<ThingTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<Thing>(
      row,
      conflictColumns: conflictColumns(Thing.t),
      updateColumns: updateColumns?.call(Thing.t),
      updateWhere: updateWhere?.call(Thing.t),
      transaction: transaction,
    );
  }

  /// Updates all [Thing]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Thing>> update(
    _is.DatabaseSession session,
    List<Thing> rows, {
    _is.ColumnSelections<ThingTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<Thing>(
      rows,
      columns: columns?.call(Thing.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [Thing]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<Thing> updateRow(
    _is.DatabaseSession session,
    Thing row, {
    _is.ColumnSelections<ThingTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<Thing>(
      row,
      columns: columns?.call(Thing.t),
      transaction: transaction,
    );
  }

  /// Updates a single [Thing] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<Thing?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<ThingUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<Thing>(
      id,
      columnValues: columnValues(Thing.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [Thing]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Thing>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<ThingUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<ThingTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<Thing>(
      columnValues: columnValues(Thing.t.updateTable),
      where: where(Thing.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [Thing]s in the list and returns the deleted rows.
  ///
  /// To specify the order of the returned rows use [orderBy] or [orderByList]
  /// when sorting by multiple columns.
  ///
  /// This is an atomic operation, meaning that if one of the rows fail to
  /// be deleted, none of the rows will be deleted.
  ///
  /// If [noReturn] is set to `true`, the deleted rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Thing>> delete(
    _is.DatabaseSession session,
    List<Thing> rows, {
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<Thing>(
      rows,
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [Thing].
  Future<Thing> deleteRow(
    _is.DatabaseSession session,
    Thing row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<Thing>(
      row,
      transaction: transaction,
    );
  }

  /// Deletes all rows matching the [where] expression.
  ///
  /// To specify the order of the returned rows use [orderBy] or [orderByList]
  /// when sorting by multiple columns.
  ///
  /// If [noReturn] is set to `true`, the deleted rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Thing>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<ThingTable> where,
    _is.OrderByBuilder<ThingTable>? orderBy,
    _is.OrderByListBuilder<ThingTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<Thing>(
      where: where(Thing.t),
      orderBy: orderBy?.call(Thing.t),
      orderByList: orderByList?.call(Thing.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<ThingTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<Thing>(
      where: where?.call(Thing.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [Thing] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<ThingTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<Thing>(
      where: where(Thing.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}

class ThingAttachRowRepository {
  const ThingAttachRowRepository._();

  /// Creates a relation between the given [Thing] and [Household]
  /// by setting the [Thing]'s foreign key `householdId` to refer to the [Household].
  Future<void> household(
    _is.DatabaseSession session,
    Thing thing,
    _iyyunadd.Household household, {
    _is.Transaction? transaction,
  }) async {
    if (thing.id == null) {
      throw ArgumentError.notNull('thing.id');
    }
    if (household.id == null) {
      throw ArgumentError.notNull('household.id');
    }

    var $thing = thing.copyWith(householdId: household.id);
    await session.db.updateRow<Thing>(
      $thing,
      columns: [Thing.t.householdId],
      transaction: transaction,
    );
  }
}
