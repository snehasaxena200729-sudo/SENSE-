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

/// An earlier home map, to go back to.
abstract class LayoutVersion
    implements _is.TableRow<int?>, _is.ProtocolSerialization {
  LayoutVersion._({
    this.id,
    required this.householdId,
    this.household,
    required this.savedAt,
    required this.layout,
  });

  factory LayoutVersion({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required DateTime savedAt,
    required String layout,
  }) = _LayoutVersionImpl;

  factory LayoutVersion.fromJson(Map<String, dynamic> jsonSerialization) {
    return LayoutVersion(
      id: jsonSerialization['id'] as int?,
      householdId: jsonSerialization['householdId'] as int,
      household: jsonSerialization['household'] == null
          ? null
          : _itpiqesk.Protocol().deserialize<_iyyunadd.Household>(
              jsonSerialization['household'],
            ),
      savedAt: _is.DateTimeJsonExtension.fromJson(jsonSerialization['savedAt']),
      layout: jsonSerialization['layout'] as String,
    );
  }

  static final t = LayoutVersionTable();

  static const db = LayoutVersionRepository._();

  @override
  int? id;

  int householdId;

  _iyyunadd.Household? household;

  DateTime savedAt;

  String layout;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [LayoutVersion]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  LayoutVersion copyWith({
    int? id,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedLayoutVersion$household(),
    DateTime? savedAt,
    String? layout,
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'LayoutVersion',
      if (id != null) 'id': id,
      'householdId': householdId,
      if (household != null) 'household': household?.toJson(),
      'savedAt': savedAt.toJson(),
      'layout': layout,
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static LayoutVersionInclude include({_iyyunadd.HouseholdInclude? household}) {
    return LayoutVersionInclude._(household: household);
  }

  static LayoutVersionIncludeList includeList({
    _is.WhereExpressionBuilder<LayoutVersionTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    LayoutVersionInclude? include,
  }) {
    return LayoutVersionIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _UndefinedLayoutVersion$household extends _is.UndefinedSentinel
    implements _iyyunadd.Household {
  const _UndefinedLayoutVersion$household();
}

class _LayoutVersionImpl extends LayoutVersion {
  _LayoutVersionImpl({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required DateTime savedAt,
    required String layout,
  }) : super._(
         id: id,
         householdId: householdId,
         household: household,
         savedAt: savedAt,
         layout: layout,
       );

  /// Returns a shallow copy of this [LayoutVersion]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  LayoutVersion copyWith({
    Object? id = _Undefined,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedLayoutVersion$household(),
    DateTime? savedAt,
    String? layout,
  }) {
    return LayoutVersion(
      id: id is int? ? id : this.id,
      householdId: householdId ?? this.householdId,
      household: household is _is.UndefinedSentinel
          ? this.household?.copyWith()
          : household,
      savedAt: savedAt ?? this.savedAt,
      layout: layout ?? this.layout,
    );
  }
}

class LayoutVersionUpdateTable extends _is.UpdateTable<LayoutVersionTable> {
  LayoutVersionUpdateTable(super.table);

  _is.ColumnValue<int, int> householdId(int value) => _is.ColumnValue(
    table.householdId,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> savedAt(DateTime value) =>
      _is.ColumnValue(
        table.savedAt,
        value,
      );

  _is.ColumnValue<String, String> layout(String value) => _is.ColumnValue(
    table.layout,
    value,
  );
}

class LayoutVersionTable extends _is.Table<int?> {
  LayoutVersionTable({super.tableRelation})
    : super(tableName: 'layout_version') {
    updateTable = LayoutVersionUpdateTable(this);
    householdId = _is.ColumnInt(
      'householdId',
      this,
    );
    savedAt = _is.ColumnDateTime(
      'savedAt',
      this,
    );
    layout = _is.ColumnString(
      'layout',
      this,
    );
  }

  late final LayoutVersionUpdateTable updateTable;

  late final _is.ColumnInt householdId;

  _iyyunadd.HouseholdTable? _household;

  late final _is.ColumnDateTime savedAt;

  late final _is.ColumnString layout;

  _iyyunadd.HouseholdTable get household {
    if (_household != null) return _household!;
    _household = _is.createRelationTable(
      relationFieldName: 'household',
      field: LayoutVersion.t.householdId,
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
    savedAt,
    layout,
  ];

  @override
  _is.Table? getRelationTable(String relationField) {
    if (relationField == 'household') {
      return household;
    }
    return null;
  }
}

class LayoutVersionInclude extends _is.IncludeObject {
  LayoutVersionInclude._({_iyyunadd.HouseholdInclude? household}) {
    _household = household;
  }

  _iyyunadd.HouseholdInclude? _household;

  @override
  Map<String, _is.Include?> get includes => {'household': _household};

  @override
  _is.Table<int?> get table => LayoutVersion.t;
}

class LayoutVersionIncludeList extends _is.IncludeList {
  LayoutVersionIncludeList._({
    _is.WhereExpressionBuilder<LayoutVersionTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(LayoutVersion.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => LayoutVersion.t;
}

class LayoutVersionRepository {
  const LayoutVersionRepository._();

  final attachRow = const LayoutVersionAttachRowRepository._();

  /// Returns a list of [LayoutVersion]s matching the given query parameters.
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
  Future<List<LayoutVersion>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<LayoutVersionTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    _is.Transaction? transaction,
    LayoutVersionInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<LayoutVersion>(
      where: where?.call(LayoutVersion.t),
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [LayoutVersion]s matching the given query parameters every time the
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
  /// to that set. Pass [Table] instances such as `LayoutVersion.t`.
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
  _ida.Stream<List<LayoutVersion>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<LayoutVersionTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    LayoutVersionInclude? include,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<LayoutVersion>(
      where: where?.call(LayoutVersion.t),
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      limit: limit,
      offset: offset,
      include: include,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [LayoutVersion] matching the given query parameters.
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
  Future<LayoutVersion?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<LayoutVersionTable>? where,
    int? offset,
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    _is.Transaction? transaction,
    LayoutVersionInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<LayoutVersion>(
      where: where?.call(LayoutVersion.t),
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [LayoutVersion] by its [id] or null if no such row exists.
  Future<LayoutVersion?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    LayoutVersionInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<LayoutVersion>(
      id,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [LayoutVersion]s in the list and returns the inserted rows.
  ///
  /// The returned [LayoutVersion]s will have their `id` fields set.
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
  Future<List<LayoutVersion>> insert(
    _is.DatabaseSession session,
    List<LayoutVersion> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<LayoutVersion>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [LayoutVersion] and returns the inserted row.
  ///
  /// The returned [LayoutVersion] will have its `id` field set.
  Future<LayoutVersion> insertRow(
    _is.DatabaseSession session,
    LayoutVersion row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<LayoutVersion>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [LayoutVersion]s in the list and returns the resulting rows.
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
  /// The returned [LayoutVersion]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<LayoutVersion>> upsert(
    _is.DatabaseSession session,
    List<LayoutVersion> rows, {
    required _is.ColumnSelections<LayoutVersionTable> conflictColumns,
    _is.ColumnSelections<LayoutVersionTable>? updateColumns,
    _is.WhereExpressionBuilder<LayoutVersionTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<LayoutVersion>(
      rows,
      conflictColumns: conflictColumns(LayoutVersion.t),
      updateColumns: updateColumns?.call(LayoutVersion.t),
      updateWhere: updateWhere?.call(LayoutVersion.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [LayoutVersion] and returns the resulting row.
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
  /// The returned [LayoutVersion] will have its `id` field set.
  Future<LayoutVersion?> upsertRow(
    _is.DatabaseSession session,
    LayoutVersion row, {
    required _is.ColumnSelections<LayoutVersionTable> conflictColumns,
    _is.ColumnSelections<LayoutVersionTable>? updateColumns,
    _is.WhereExpressionBuilder<LayoutVersionTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<LayoutVersion>(
      row,
      conflictColumns: conflictColumns(LayoutVersion.t),
      updateColumns: updateColumns?.call(LayoutVersion.t),
      updateWhere: updateWhere?.call(LayoutVersion.t),
      transaction: transaction,
    );
  }

  /// Updates all [LayoutVersion]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<LayoutVersion>> update(
    _is.DatabaseSession session,
    List<LayoutVersion> rows, {
    _is.ColumnSelections<LayoutVersionTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<LayoutVersion>(
      rows,
      columns: columns?.call(LayoutVersion.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [LayoutVersion]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<LayoutVersion> updateRow(
    _is.DatabaseSession session,
    LayoutVersion row, {
    _is.ColumnSelections<LayoutVersionTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<LayoutVersion>(
      row,
      columns: columns?.call(LayoutVersion.t),
      transaction: transaction,
    );
  }

  /// Updates a single [LayoutVersion] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<LayoutVersion?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<LayoutVersionUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<LayoutVersion>(
      id,
      columnValues: columnValues(LayoutVersion.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [LayoutVersion]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<LayoutVersion>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<LayoutVersionUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<LayoutVersionTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<LayoutVersion>(
      columnValues: columnValues(LayoutVersion.t.updateTable),
      where: where(LayoutVersion.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [LayoutVersion]s in the list and returns the deleted rows.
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
  Future<List<LayoutVersion>> delete(
    _is.DatabaseSession session,
    List<LayoutVersion> rows, {
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<LayoutVersion>(
      rows,
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [LayoutVersion].
  Future<LayoutVersion> deleteRow(
    _is.DatabaseSession session,
    LayoutVersion row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<LayoutVersion>(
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
  Future<List<LayoutVersion>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<LayoutVersionTable> where,
    _is.OrderByBuilder<LayoutVersionTable>? orderBy,
    _is.OrderByListBuilder<LayoutVersionTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<LayoutVersion>(
      where: where(LayoutVersion.t),
      orderBy: orderBy?.call(LayoutVersion.t),
      orderByList: orderByList?.call(LayoutVersion.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<LayoutVersionTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<LayoutVersion>(
      where: where?.call(LayoutVersion.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [LayoutVersion] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<LayoutVersionTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<LayoutVersion>(
      where: where(LayoutVersion.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}

class LayoutVersionAttachRowRepository {
  const LayoutVersionAttachRowRepository._();

  /// Creates a relation between the given [LayoutVersion] and [Household]
  /// by setting the [LayoutVersion]'s foreign key `householdId` to refer to the [Household].
  Future<void> household(
    _is.DatabaseSession session,
    LayoutVersion layoutVersion,
    _iyyunadd.Household household, {
    _is.Transaction? transaction,
  }) async {
    if (layoutVersion.id == null) {
      throw ArgumentError.notNull('layoutVersion.id');
    }
    if (household.id == null) {
      throw ArgumentError.notNull('household.id');
    }

    var $layoutVersion = layoutVersion.copyWith(householdId: household.id);
    await session.db.updateRow<LayoutVersion>(
      $layoutVersion,
      columns: [LayoutVersion.t.householdId],
      transaction: transaction,
    );
  }
}
