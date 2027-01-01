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

/// One emergency.
abstract class SosAlert
    implements _is.TableRow<int?>, _is.ProtocolSerialization {
  SosAlert._({
    this.id,
    required this.householdId,
    this.household,
    required this.at,
    required this.source,
    required this.detail,
    this.room,
    required this.hasSnapshot,
    this.dismissedAt,
  });

  factory SosAlert({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required DateTime at,
    required String source,
    required String detail,
    String? room,
    required bool hasSnapshot,
    DateTime? dismissedAt,
  }) = _SosAlertImpl;

  factory SosAlert.fromJson(Map<String, dynamic> jsonSerialization) {
    return SosAlert(
      id: jsonSerialization['id'] as int?,
      householdId: jsonSerialization['householdId'] as int,
      household: jsonSerialization['household'] == null
          ? null
          : _itpiqesk.Protocol().deserialize<_iyyunadd.Household>(
              jsonSerialization['household'],
            ),
      at: _is.DateTimeJsonExtension.fromJson(jsonSerialization['at']),
      source: jsonSerialization['source'] as String,
      detail: jsonSerialization['detail'] as String,
      room: jsonSerialization['room'] as String?,
      hasSnapshot: _is.BoolJsonExtension.fromJson(
        jsonSerialization['hasSnapshot'],
      ),
      dismissedAt: jsonSerialization['dismissedAt'] == null
          ? null
          : _is.DateTimeJsonExtension.fromJson(
              jsonSerialization['dismissedAt'],
            ),
    );
  }

  static final t = SosAlertTable();

  static const db = SosAlertRepository._();

  @override
  int? id;

  int householdId;

  _iyyunadd.Household? household;

  DateTime at;

  String source;

  String detail;

  String? room;

  bool hasSnapshot;

  DateTime? dismissedAt;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [SosAlert]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  SosAlert copyWith({
    int? id,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedSosAlert$household(),
    DateTime? at,
    String? source,
    String? detail,
    String? room,
    bool? hasSnapshot,
    DateTime? dismissedAt = const _is.$UndefinedDateTime(),
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'SosAlert',
      if (id != null) 'id': id,
      'householdId': householdId,
      if (household != null) 'household': household?.toJson(),
      'at': at.toJson(),
      'source': source,
      'detail': detail,
      if (room != null) 'room': room,
      'hasSnapshot': hasSnapshot,
      if (dismissedAt != null) 'dismissedAt': dismissedAt?.toJson(),
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static SosAlertInclude include({_iyyunadd.HouseholdInclude? household}) {
    return SosAlertInclude._(household: household);
  }

  static SosAlertIncludeList includeList({
    _is.WhereExpressionBuilder<SosAlertTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    SosAlertInclude? include,
  }) {
    return SosAlertIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _UndefinedSosAlert$household extends _is.UndefinedSentinel
    implements _iyyunadd.Household {
  const _UndefinedSosAlert$household();
}

class _SosAlertImpl extends SosAlert {
  _SosAlertImpl({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required DateTime at,
    required String source,
    required String detail,
    String? room,
    required bool hasSnapshot,
    DateTime? dismissedAt,
  }) : super._(
         id: id,
         householdId: householdId,
         household: household,
         at: at,
         source: source,
         detail: detail,
         room: room,
         hasSnapshot: hasSnapshot,
         dismissedAt: dismissedAt,
       );

  /// Returns a shallow copy of this [SosAlert]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  SosAlert copyWith({
    Object? id = _Undefined,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedSosAlert$household(),
    DateTime? at,
    String? source,
    String? detail,
    Object? room = _Undefined,
    bool? hasSnapshot,
    DateTime? dismissedAt = const _is.$UndefinedDateTime(),
  }) {
    return SosAlert(
      id: id is int? ? id : this.id,
      householdId: householdId ?? this.householdId,
      household: household is _is.UndefinedSentinel
          ? this.household?.copyWith()
          : household,
      at: at ?? this.at,
      source: source ?? this.source,
      detail: detail ?? this.detail,
      room: room is String? ? room : this.room,
      hasSnapshot: hasSnapshot ?? this.hasSnapshot,
      dismissedAt: dismissedAt is _is.UndefinedSentinel
          ? this.dismissedAt
          : dismissedAt,
    );
  }
}

class SosAlertUpdateTable extends _is.UpdateTable<SosAlertTable> {
  SosAlertUpdateTable(super.table);

  _is.ColumnValue<int, int> householdId(int value) => _is.ColumnValue(
    table.householdId,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> at(DateTime value) => _is.ColumnValue(
    table.at,
    value,
  );

  _is.ColumnValue<String, String> source(String value) => _is.ColumnValue(
    table.source,
    value,
  );

  _is.ColumnValue<String, String> detail(String value) => _is.ColumnValue(
    table.detail,
    value,
  );

  _is.ColumnValue<String, String> room(String? value) => _is.ColumnValue(
    table.room,
    value,
  );

  _is.ColumnValue<bool, bool> hasSnapshot(bool value) => _is.ColumnValue(
    table.hasSnapshot,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> dismissedAt(DateTime? value) =>
      _is.ColumnValue(
        table.dismissedAt,
        value,
      );
}

class SosAlertTable extends _is.Table<int?> {
  SosAlertTable({super.tableRelation}) : super(tableName: 'sos_alert') {
    updateTable = SosAlertUpdateTable(this);
    householdId = _is.ColumnInt(
      'householdId',
      this,
    );
    at = _is.ColumnDateTime(
      'at',
      this,
    );
    source = _is.ColumnString(
      'source',
      this,
    );
    detail = _is.ColumnString(
      'detail',
      this,
    );
    room = _is.ColumnString(
      'room',
      this,
    );
    hasSnapshot = _is.ColumnBool(
      'hasSnapshot',
      this,
    );
    dismissedAt = _is.ColumnDateTime(
      'dismissedAt',
      this,
    );
  }

  late final SosAlertUpdateTable updateTable;

  late final _is.ColumnInt householdId;

  _iyyunadd.HouseholdTable? _household;

  late final _is.ColumnDateTime at;

  late final _is.ColumnString source;

  late final _is.ColumnString detail;

  late final _is.ColumnString room;

  late final _is.ColumnBool hasSnapshot;

  late final _is.ColumnDateTime dismissedAt;

  _iyyunadd.HouseholdTable get household {
    if (_household != null) return _household!;
    _household = _is.createRelationTable(
      relationFieldName: 'household',
      field: SosAlert.t.householdId,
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
    at,
    source,
    detail,
    room,
    hasSnapshot,
    dismissedAt,
  ];

  @override
  _is.Table? getRelationTable(String relationField) {
    if (relationField == 'household') {
      return household;
    }
    return null;
  }
}

class SosAlertInclude extends _is.IncludeObject {
  SosAlertInclude._({_iyyunadd.HouseholdInclude? household}) {
    _household = household;
  }

  _iyyunadd.HouseholdInclude? _household;

  @override
  Map<String, _is.Include?> get includes => {'household': _household};

  @override
  _is.Table<int?> get table => SosAlert.t;
}

class SosAlertIncludeList extends _is.IncludeList {
  SosAlertIncludeList._({
    _is.WhereExpressionBuilder<SosAlertTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(SosAlert.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => SosAlert.t;
}

class SosAlertRepository {
  const SosAlertRepository._();

  final attachRow = const SosAlertAttachRowRepository._();

  /// Returns a list of [SosAlert]s matching the given query parameters.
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
  Future<List<SosAlert>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<SosAlertTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    _is.Transaction? transaction,
    SosAlertInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<SosAlert>(
      where: where?.call(SosAlert.t),
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [SosAlert]s matching the given query parameters every time the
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
  /// to that set. Pass [Table] instances such as `SosAlert.t`.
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
  _ida.Stream<List<SosAlert>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<SosAlertTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    SosAlertInclude? include,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<SosAlert>(
      where: where?.call(SosAlert.t),
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      limit: limit,
      offset: offset,
      include: include,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [SosAlert] matching the given query parameters.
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
  Future<SosAlert?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<SosAlertTable>? where,
    int? offset,
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    _is.Transaction? transaction,
    SosAlertInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<SosAlert>(
      where: where?.call(SosAlert.t),
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [SosAlert] by its [id] or null if no such row exists.
  Future<SosAlert?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    SosAlertInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<SosAlert>(
      id,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [SosAlert]s in the list and returns the inserted rows.
  ///
  /// The returned [SosAlert]s will have their `id` fields set.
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
  Future<List<SosAlert>> insert(
    _is.DatabaseSession session,
    List<SosAlert> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<SosAlert>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [SosAlert] and returns the inserted row.
  ///
  /// The returned [SosAlert] will have its `id` field set.
  Future<SosAlert> insertRow(
    _is.DatabaseSession session,
    SosAlert row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<SosAlert>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [SosAlert]s in the list and returns the resulting rows.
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
  /// The returned [SosAlert]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<SosAlert>> upsert(
    _is.DatabaseSession session,
    List<SosAlert> rows, {
    required _is.ColumnSelections<SosAlertTable> conflictColumns,
    _is.ColumnSelections<SosAlertTable>? updateColumns,
    _is.WhereExpressionBuilder<SosAlertTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<SosAlert>(
      rows,
      conflictColumns: conflictColumns(SosAlert.t),
      updateColumns: updateColumns?.call(SosAlert.t),
      updateWhere: updateWhere?.call(SosAlert.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [SosAlert] and returns the resulting row.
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
  /// The returned [SosAlert] will have its `id` field set.
  Future<SosAlert?> upsertRow(
    _is.DatabaseSession session,
    SosAlert row, {
    required _is.ColumnSelections<SosAlertTable> conflictColumns,
    _is.ColumnSelections<SosAlertTable>? updateColumns,
    _is.WhereExpressionBuilder<SosAlertTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<SosAlert>(
      row,
      conflictColumns: conflictColumns(SosAlert.t),
      updateColumns: updateColumns?.call(SosAlert.t),
      updateWhere: updateWhere?.call(SosAlert.t),
      transaction: transaction,
    );
  }

  /// Updates all [SosAlert]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<SosAlert>> update(
    _is.DatabaseSession session,
    List<SosAlert> rows, {
    _is.ColumnSelections<SosAlertTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<SosAlert>(
      rows,
      columns: columns?.call(SosAlert.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [SosAlert]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<SosAlert> updateRow(
    _is.DatabaseSession session,
    SosAlert row, {
    _is.ColumnSelections<SosAlertTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<SosAlert>(
      row,
      columns: columns?.call(SosAlert.t),
      transaction: transaction,
    );
  }

  /// Updates a single [SosAlert] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<SosAlert?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<SosAlertUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<SosAlert>(
      id,
      columnValues: columnValues(SosAlert.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [SosAlert]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<SosAlert>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<SosAlertUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<SosAlertTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<SosAlert>(
      columnValues: columnValues(SosAlert.t.updateTable),
      where: where(SosAlert.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [SosAlert]s in the list and returns the deleted rows.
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
  Future<List<SosAlert>> delete(
    _is.DatabaseSession session,
    List<SosAlert> rows, {
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<SosAlert>(
      rows,
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [SosAlert].
  Future<SosAlert> deleteRow(
    _is.DatabaseSession session,
    SosAlert row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<SosAlert>(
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
  Future<List<SosAlert>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<SosAlertTable> where,
    _is.OrderByBuilder<SosAlertTable>? orderBy,
    _is.OrderByListBuilder<SosAlertTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<SosAlert>(
      where: where(SosAlert.t),
      orderBy: orderBy?.call(SosAlert.t),
      orderByList: orderByList?.call(SosAlert.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<SosAlertTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<SosAlert>(
      where: where?.call(SosAlert.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [SosAlert] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<SosAlertTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<SosAlert>(
      where: where(SosAlert.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}

class SosAlertAttachRowRepository {
  const SosAlertAttachRowRepository._();

  /// Creates a relation between the given [SosAlert] and [Household]
  /// by setting the [SosAlert]'s foreign key `householdId` to refer to the [Household].
  Future<void> household(
    _is.DatabaseSession session,
    SosAlert sosAlert,
    _iyyunadd.Household household, {
    _is.Transaction? transaction,
  }) async {
    if (sosAlert.id == null) {
      throw ArgumentError.notNull('sosAlert.id');
    }
    if (household.id == null) {
      throw ArgumentError.notNull('household.id');
    }

    var $sosAlert = sosAlert.copyWith(householdId: household.id);
    await session.db.updateRow<SosAlert>(
      $sosAlert,
      columns: [SosAlert.t.householdId],
      transaction: transaction,
    );
  }
}
