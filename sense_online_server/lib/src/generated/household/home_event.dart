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

/// Something that changed at home.
abstract class HomeEvent
    implements _is.TableRow<int?>, _is.ProtocolSerialization {
  HomeEvent._({
    this.id,
    required this.householdId,
    this.household,
    required this.at,
    required this.name,
    required this.event,
    this.zone,
    this.detail,
  });

  factory HomeEvent({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required DateTime at,
    required String name,
    required String event,
    String? zone,
    String? detail,
  }) = _HomeEventImpl;

  factory HomeEvent.fromJson(Map<String, dynamic> jsonSerialization) {
    return HomeEvent(
      id: jsonSerialization['id'] as int?,
      householdId: jsonSerialization['householdId'] as int,
      household: jsonSerialization['household'] == null
          ? null
          : _itpiqesk.Protocol().deserialize<_iyyunadd.Household>(
              jsonSerialization['household'],
            ),
      at: _is.DateTimeJsonExtension.fromJson(jsonSerialization['at']),
      name: jsonSerialization['name'] as String,
      event: jsonSerialization['event'] as String,
      zone: jsonSerialization['zone'] as String?,
      detail: jsonSerialization['detail'] as String?,
    );
  }

  static final t = HomeEventTable();

  static const db = HomeEventRepository._();

  @override
  int? id;

  int householdId;

  _iyyunadd.Household? household;

  DateTime at;

  String name;

  String event;

  String? zone;

  String? detail;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [HomeEvent]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  HomeEvent copyWith({
    int? id,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedHomeEvent$household(),
    DateTime? at,
    String? name,
    String? event,
    String? zone,
    String? detail,
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'HomeEvent',
      if (id != null) 'id': id,
      'householdId': householdId,
      if (household != null) 'household': household?.toJson(),
      'at': at.toJson(),
      'name': name,
      'event': event,
      if (zone != null) 'zone': zone,
      if (detail != null) 'detail': detail,
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static HomeEventInclude include({_iyyunadd.HouseholdInclude? household}) {
    return HomeEventInclude._(household: household);
  }

  static HomeEventIncludeList includeList({
    _is.WhereExpressionBuilder<HomeEventTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    HomeEventInclude? include,
  }) {
    return HomeEventIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _UndefinedHomeEvent$household extends _is.UndefinedSentinel
    implements _iyyunadd.Household {
  const _UndefinedHomeEvent$household();
}

class _HomeEventImpl extends HomeEvent {
  _HomeEventImpl({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required DateTime at,
    required String name,
    required String event,
    String? zone,
    String? detail,
  }) : super._(
         id: id,
         householdId: householdId,
         household: household,
         at: at,
         name: name,
         event: event,
         zone: zone,
         detail: detail,
       );

  /// Returns a shallow copy of this [HomeEvent]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  HomeEvent copyWith({
    Object? id = _Undefined,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedHomeEvent$household(),
    DateTime? at,
    String? name,
    String? event,
    Object? zone = _Undefined,
    Object? detail = _Undefined,
  }) {
    return HomeEvent(
      id: id is int? ? id : this.id,
      householdId: householdId ?? this.householdId,
      household: household is _is.UndefinedSentinel
          ? this.household?.copyWith()
          : household,
      at: at ?? this.at,
      name: name ?? this.name,
      event: event ?? this.event,
      zone: zone is String? ? zone : this.zone,
      detail: detail is String? ? detail : this.detail,
    );
  }
}

class HomeEventUpdateTable extends _is.UpdateTable<HomeEventTable> {
  HomeEventUpdateTable(super.table);

  _is.ColumnValue<int, int> householdId(int value) => _is.ColumnValue(
    table.householdId,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> at(DateTime value) => _is.ColumnValue(
    table.at,
    value,
  );

  _is.ColumnValue<String, String> name(String value) => _is.ColumnValue(
    table.name,
    value,
  );

  _is.ColumnValue<String, String> event(String value) => _is.ColumnValue(
    table.event,
    value,
  );

  _is.ColumnValue<String, String> zone(String? value) => _is.ColumnValue(
    table.zone,
    value,
  );

  _is.ColumnValue<String, String> detail(String? value) => _is.ColumnValue(
    table.detail,
    value,
  );
}

class HomeEventTable extends _is.Table<int?> {
  HomeEventTable({super.tableRelation}) : super(tableName: 'home_event') {
    updateTable = HomeEventUpdateTable(this);
    householdId = _is.ColumnInt(
      'householdId',
      this,
    );
    at = _is.ColumnDateTime(
      'at',
      this,
    );
    name = _is.ColumnString(
      'name',
      this,
    );
    event = _is.ColumnString(
      'event',
      this,
    );
    zone = _is.ColumnString(
      'zone',
      this,
    );
    detail = _is.ColumnString(
      'detail',
      this,
    );
  }

  late final HomeEventUpdateTable updateTable;

  late final _is.ColumnInt householdId;

  _iyyunadd.HouseholdTable? _household;

  late final _is.ColumnDateTime at;

  late final _is.ColumnString name;

  late final _is.ColumnString event;

  late final _is.ColumnString zone;

  late final _is.ColumnString detail;

  _iyyunadd.HouseholdTable get household {
    if (_household != null) return _household!;
    _household = _is.createRelationTable(
      relationFieldName: 'household',
      field: HomeEvent.t.householdId,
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
    name,
    event,
    zone,
    detail,
  ];

  @override
  _is.Table? getRelationTable(String relationField) {
    if (relationField == 'household') {
      return household;
    }
    return null;
  }
}

class HomeEventInclude extends _is.IncludeObject {
  HomeEventInclude._({_iyyunadd.HouseholdInclude? household}) {
    _household = household;
  }

  _iyyunadd.HouseholdInclude? _household;

  @override
  Map<String, _is.Include?> get includes => {'household': _household};

  @override
  _is.Table<int?> get table => HomeEvent.t;
}

class HomeEventIncludeList extends _is.IncludeList {
  HomeEventIncludeList._({
    _is.WhereExpressionBuilder<HomeEventTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(HomeEvent.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => HomeEvent.t;
}

class HomeEventRepository {
  const HomeEventRepository._();

  final attachRow = const HomeEventAttachRowRepository._();

  /// Returns a list of [HomeEvent]s matching the given query parameters.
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
  Future<List<HomeEvent>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HomeEventTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    _is.Transaction? transaction,
    HomeEventInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<HomeEvent>(
      where: where?.call(HomeEvent.t),
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [HomeEvent]s matching the given query parameters every time the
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
  /// to that set. Pass [Table] instances such as `HomeEvent.t`.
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
  _ida.Stream<List<HomeEvent>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HomeEventTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    HomeEventInclude? include,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<HomeEvent>(
      where: where?.call(HomeEvent.t),
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      limit: limit,
      offset: offset,
      include: include,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [HomeEvent] matching the given query parameters.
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
  Future<HomeEvent?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HomeEventTable>? where,
    int? offset,
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    _is.Transaction? transaction,
    HomeEventInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<HomeEvent>(
      where: where?.call(HomeEvent.t),
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [HomeEvent] by its [id] or null if no such row exists.
  Future<HomeEvent?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    HomeEventInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<HomeEvent>(
      id,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [HomeEvent]s in the list and returns the inserted rows.
  ///
  /// The returned [HomeEvent]s will have their `id` fields set.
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
  Future<List<HomeEvent>> insert(
    _is.DatabaseSession session,
    List<HomeEvent> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<HomeEvent>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [HomeEvent] and returns the inserted row.
  ///
  /// The returned [HomeEvent] will have its `id` field set.
  Future<HomeEvent> insertRow(
    _is.DatabaseSession session,
    HomeEvent row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<HomeEvent>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [HomeEvent]s in the list and returns the resulting rows.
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
  /// The returned [HomeEvent]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<HomeEvent>> upsert(
    _is.DatabaseSession session,
    List<HomeEvent> rows, {
    required _is.ColumnSelections<HomeEventTable> conflictColumns,
    _is.ColumnSelections<HomeEventTable>? updateColumns,
    _is.WhereExpressionBuilder<HomeEventTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<HomeEvent>(
      rows,
      conflictColumns: conflictColumns(HomeEvent.t),
      updateColumns: updateColumns?.call(HomeEvent.t),
      updateWhere: updateWhere?.call(HomeEvent.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [HomeEvent] and returns the resulting row.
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
  /// The returned [HomeEvent] will have its `id` field set.
  Future<HomeEvent?> upsertRow(
    _is.DatabaseSession session,
    HomeEvent row, {
    required _is.ColumnSelections<HomeEventTable> conflictColumns,
    _is.ColumnSelections<HomeEventTable>? updateColumns,
    _is.WhereExpressionBuilder<HomeEventTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<HomeEvent>(
      row,
      conflictColumns: conflictColumns(HomeEvent.t),
      updateColumns: updateColumns?.call(HomeEvent.t),
      updateWhere: updateWhere?.call(HomeEvent.t),
      transaction: transaction,
    );
  }

  /// Updates all [HomeEvent]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<HomeEvent>> update(
    _is.DatabaseSession session,
    List<HomeEvent> rows, {
    _is.ColumnSelections<HomeEventTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<HomeEvent>(
      rows,
      columns: columns?.call(HomeEvent.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [HomeEvent]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<HomeEvent> updateRow(
    _is.DatabaseSession session,
    HomeEvent row, {
    _is.ColumnSelections<HomeEventTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<HomeEvent>(
      row,
      columns: columns?.call(HomeEvent.t),
      transaction: transaction,
    );
  }

  /// Updates a single [HomeEvent] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<HomeEvent?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<HomeEventUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<HomeEvent>(
      id,
      columnValues: columnValues(HomeEvent.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [HomeEvent]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<HomeEvent>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<HomeEventUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<HomeEventTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<HomeEvent>(
      columnValues: columnValues(HomeEvent.t.updateTable),
      where: where(HomeEvent.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [HomeEvent]s in the list and returns the deleted rows.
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
  Future<List<HomeEvent>> delete(
    _is.DatabaseSession session,
    List<HomeEvent> rows, {
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<HomeEvent>(
      rows,
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [HomeEvent].
  Future<HomeEvent> deleteRow(
    _is.DatabaseSession session,
    HomeEvent row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<HomeEvent>(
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
  Future<List<HomeEvent>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<HomeEventTable> where,
    _is.OrderByBuilder<HomeEventTable>? orderBy,
    _is.OrderByListBuilder<HomeEventTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<HomeEvent>(
      where: where(HomeEvent.t),
      orderBy: orderBy?.call(HomeEvent.t),
      orderByList: orderByList?.call(HomeEvent.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HomeEventTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<HomeEvent>(
      where: where?.call(HomeEvent.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [HomeEvent] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<HomeEventTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<HomeEvent>(
      where: where(HomeEvent.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}

class HomeEventAttachRowRepository {
  const HomeEventAttachRowRepository._();

  /// Creates a relation between the given [HomeEvent] and [Household]
  /// by setting the [HomeEvent]'s foreign key `householdId` to refer to the [Household].
  Future<void> household(
    _is.DatabaseSession session,
    HomeEvent homeEvent,
    _iyyunadd.Household household, {
    _is.Transaction? transaction,
  }) async {
    if (homeEvent.id == null) {
      throw ArgumentError.notNull('homeEvent.id');
    }
    if (household.id == null) {
      throw ArgumentError.notNull('household.id');
    }

    var $homeEvent = homeEvent.copyWith(householdId: household.id);
    await session.db.updateRow<HomeEvent>(
      $homeEvent,
      columns: [HomeEvent.t.householdId],
      transaction: transaction,
    );
  }
}
