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

/// Someone the person pays. SENSE warns about a payment code that only looks like theirs.
abstract class TrustedPayee
    implements _is.TableRow<int?>, _is.ProtocolSerialization {
  TrustedPayee._({
    this.id,
    required this.householdId,
    this.household,
    required this.label,
    this.vpa,
    this.phone,
    this.payeeName,
    bool? byVoice,
    int? timesPaid,
  }) : byVoice = byVoice ?? false,
       timesPaid = timesPaid ?? 0;

  factory TrustedPayee({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required String label,
    String? vpa,
    String? phone,
    String? payeeName,
    bool? byVoice,
    int? timesPaid,
  }) = _TrustedPayeeImpl;

  factory TrustedPayee.fromJson(Map<String, dynamic> jsonSerialization) {
    return TrustedPayee(
      id: jsonSerialization['id'] as int?,
      householdId: jsonSerialization['householdId'] as int,
      household: jsonSerialization['household'] == null
          ? null
          : _itpiqesk.Protocol().deserialize<_iyyunadd.Household>(
              jsonSerialization['household'],
            ),
      label: jsonSerialization['label'] as String,
      vpa: jsonSerialization['vpa'] as String?,
      phone: jsonSerialization['phone'] as String?,
      payeeName: jsonSerialization['payeeName'] as String?,
      byVoice: jsonSerialization['byVoice'] == null
          ? null
          : _is.BoolJsonExtension.fromJson(jsonSerialization['byVoice']),
      timesPaid: jsonSerialization['timesPaid'] as int?,
    );
  }

  static final t = TrustedPayeeTable();

  static const db = TrustedPayeeRepository._();

  @override
  int? id;

  int householdId;

  _iyyunadd.Household? household;

  String label;

  String? vpa;

  String? phone;

  String? payeeName;

  bool byVoice;

  int timesPaid;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [TrustedPayee]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  TrustedPayee copyWith({
    int? id,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedTrustedPayee$household(),
    String? label,
    String? vpa,
    String? phone,
    String? payeeName,
    bool? byVoice,
    int? timesPaid,
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'TrustedPayee',
      if (id != null) 'id': id,
      'householdId': householdId,
      if (household != null) 'household': household?.toJson(),
      'label': label,
      if (vpa != null) 'vpa': vpa,
      if (phone != null) 'phone': phone,
      if (payeeName != null) 'payeeName': payeeName,
      'byVoice': byVoice,
      'timesPaid': timesPaid,
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static TrustedPayeeInclude include({_iyyunadd.HouseholdInclude? household}) {
    return TrustedPayeeInclude._(household: household);
  }

  static TrustedPayeeIncludeList includeList({
    _is.WhereExpressionBuilder<TrustedPayeeTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    TrustedPayeeInclude? include,
  }) {
    return TrustedPayeeIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _UndefinedTrustedPayee$household extends _is.UndefinedSentinel
    implements _iyyunadd.Household {
  const _UndefinedTrustedPayee$household();
}

class _TrustedPayeeImpl extends TrustedPayee {
  _TrustedPayeeImpl({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required String label,
    String? vpa,
    String? phone,
    String? payeeName,
    bool? byVoice,
    int? timesPaid,
  }) : super._(
         id: id,
         householdId: householdId,
         household: household,
         label: label,
         vpa: vpa,
         phone: phone,
         payeeName: payeeName,
         byVoice: byVoice,
         timesPaid: timesPaid,
       );

  /// Returns a shallow copy of this [TrustedPayee]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  TrustedPayee copyWith({
    Object? id = _Undefined,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedTrustedPayee$household(),
    String? label,
    Object? vpa = _Undefined,
    Object? phone = _Undefined,
    Object? payeeName = _Undefined,
    bool? byVoice,
    int? timesPaid,
  }) {
    return TrustedPayee(
      id: id is int? ? id : this.id,
      householdId: householdId ?? this.householdId,
      household: household is _is.UndefinedSentinel
          ? this.household?.copyWith()
          : household,
      label: label ?? this.label,
      vpa: vpa is String? ? vpa : this.vpa,
      phone: phone is String? ? phone : this.phone,
      payeeName: payeeName is String? ? payeeName : this.payeeName,
      byVoice: byVoice ?? this.byVoice,
      timesPaid: timesPaid ?? this.timesPaid,
    );
  }
}

class TrustedPayeeUpdateTable extends _is.UpdateTable<TrustedPayeeTable> {
  TrustedPayeeUpdateTable(super.table);

  _is.ColumnValue<int, int> householdId(int value) => _is.ColumnValue(
    table.householdId,
    value,
  );

  _is.ColumnValue<String, String> label(String value) => _is.ColumnValue(
    table.label,
    value,
  );

  _is.ColumnValue<String, String> vpa(String? value) => _is.ColumnValue(
    table.vpa,
    value,
  );

  _is.ColumnValue<String, String> phone(String? value) => _is.ColumnValue(
    table.phone,
    value,
  );

  _is.ColumnValue<String, String> payeeName(String? value) => _is.ColumnValue(
    table.payeeName,
    value,
  );

  _is.ColumnValue<bool, bool> byVoice(bool value) => _is.ColumnValue(
    table.byVoice,
    value,
  );

  _is.ColumnValue<int, int> timesPaid(int value) => _is.ColumnValue(
    table.timesPaid,
    value,
  );
}

class TrustedPayeeTable extends _is.Table<int?> {
  TrustedPayeeTable({super.tableRelation}) : super(tableName: 'trusted_payee') {
    updateTable = TrustedPayeeUpdateTable(this);
    householdId = _is.ColumnInt(
      'householdId',
      this,
    );
    label = _is.ColumnString(
      'label',
      this,
    );
    vpa = _is.ColumnString(
      'vpa',
      this,
    );
    phone = _is.ColumnString(
      'phone',
      this,
    );
    payeeName = _is.ColumnString(
      'payeeName',
      this,
    );
    byVoice = _is.ColumnBool(
      'byVoice',
      this,
      hasDefault: true,
    );
    timesPaid = _is.ColumnInt(
      'timesPaid',
      this,
      hasDefault: true,
    );
  }

  late final TrustedPayeeUpdateTable updateTable;

  late final _is.ColumnInt householdId;

  _iyyunadd.HouseholdTable? _household;

  late final _is.ColumnString label;

  late final _is.ColumnString vpa;

  late final _is.ColumnString phone;

  late final _is.ColumnString payeeName;

  late final _is.ColumnBool byVoice;

  late final _is.ColumnInt timesPaid;

  _iyyunadd.HouseholdTable get household {
    if (_household != null) return _household!;
    _household = _is.createRelationTable(
      relationFieldName: 'household',
      field: TrustedPayee.t.householdId,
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
    label,
    vpa,
    phone,
    payeeName,
    byVoice,
    timesPaid,
  ];

  @override
  _is.Table? getRelationTable(String relationField) {
    if (relationField == 'household') {
      return household;
    }
    return null;
  }
}

class TrustedPayeeInclude extends _is.IncludeObject {
  TrustedPayeeInclude._({_iyyunadd.HouseholdInclude? household}) {
    _household = household;
  }

  _iyyunadd.HouseholdInclude? _household;

  @override
  Map<String, _is.Include?> get includes => {'household': _household};

  @override
  _is.Table<int?> get table => TrustedPayee.t;
}

class TrustedPayeeIncludeList extends _is.IncludeList {
  TrustedPayeeIncludeList._({
    _is.WhereExpressionBuilder<TrustedPayeeTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(TrustedPayee.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => TrustedPayee.t;
}

class TrustedPayeeRepository {
  const TrustedPayeeRepository._();

  final attachRow = const TrustedPayeeAttachRowRepository._();

  /// Returns a list of [TrustedPayee]s matching the given query parameters.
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
  Future<List<TrustedPayee>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<TrustedPayeeTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    _is.Transaction? transaction,
    TrustedPayeeInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<TrustedPayee>(
      where: where?.call(TrustedPayee.t),
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [TrustedPayee]s matching the given query parameters every time the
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
  /// to that set. Pass [Table] instances such as `TrustedPayee.t`.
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
  _ida.Stream<List<TrustedPayee>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<TrustedPayeeTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    TrustedPayeeInclude? include,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<TrustedPayee>(
      where: where?.call(TrustedPayee.t),
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      limit: limit,
      offset: offset,
      include: include,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [TrustedPayee] matching the given query parameters.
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
  Future<TrustedPayee?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<TrustedPayeeTable>? where,
    int? offset,
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    _is.Transaction? transaction,
    TrustedPayeeInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<TrustedPayee>(
      where: where?.call(TrustedPayee.t),
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [TrustedPayee] by its [id] or null if no such row exists.
  Future<TrustedPayee?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    TrustedPayeeInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<TrustedPayee>(
      id,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [TrustedPayee]s in the list and returns the inserted rows.
  ///
  /// The returned [TrustedPayee]s will have their `id` fields set.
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
  Future<List<TrustedPayee>> insert(
    _is.DatabaseSession session,
    List<TrustedPayee> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<TrustedPayee>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [TrustedPayee] and returns the inserted row.
  ///
  /// The returned [TrustedPayee] will have its `id` field set.
  Future<TrustedPayee> insertRow(
    _is.DatabaseSession session,
    TrustedPayee row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<TrustedPayee>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [TrustedPayee]s in the list and returns the resulting rows.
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
  /// The returned [TrustedPayee]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<TrustedPayee>> upsert(
    _is.DatabaseSession session,
    List<TrustedPayee> rows, {
    required _is.ColumnSelections<TrustedPayeeTable> conflictColumns,
    _is.ColumnSelections<TrustedPayeeTable>? updateColumns,
    _is.WhereExpressionBuilder<TrustedPayeeTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<TrustedPayee>(
      rows,
      conflictColumns: conflictColumns(TrustedPayee.t),
      updateColumns: updateColumns?.call(TrustedPayee.t),
      updateWhere: updateWhere?.call(TrustedPayee.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [TrustedPayee] and returns the resulting row.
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
  /// The returned [TrustedPayee] will have its `id` field set.
  Future<TrustedPayee?> upsertRow(
    _is.DatabaseSession session,
    TrustedPayee row, {
    required _is.ColumnSelections<TrustedPayeeTable> conflictColumns,
    _is.ColumnSelections<TrustedPayeeTable>? updateColumns,
    _is.WhereExpressionBuilder<TrustedPayeeTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<TrustedPayee>(
      row,
      conflictColumns: conflictColumns(TrustedPayee.t),
      updateColumns: updateColumns?.call(TrustedPayee.t),
      updateWhere: updateWhere?.call(TrustedPayee.t),
      transaction: transaction,
    );
  }

  /// Updates all [TrustedPayee]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<TrustedPayee>> update(
    _is.DatabaseSession session,
    List<TrustedPayee> rows, {
    _is.ColumnSelections<TrustedPayeeTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<TrustedPayee>(
      rows,
      columns: columns?.call(TrustedPayee.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [TrustedPayee]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<TrustedPayee> updateRow(
    _is.DatabaseSession session,
    TrustedPayee row, {
    _is.ColumnSelections<TrustedPayeeTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<TrustedPayee>(
      row,
      columns: columns?.call(TrustedPayee.t),
      transaction: transaction,
    );
  }

  /// Updates a single [TrustedPayee] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<TrustedPayee?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<TrustedPayeeUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<TrustedPayee>(
      id,
      columnValues: columnValues(TrustedPayee.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [TrustedPayee]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<TrustedPayee>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<TrustedPayeeUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<TrustedPayeeTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<TrustedPayee>(
      columnValues: columnValues(TrustedPayee.t.updateTable),
      where: where(TrustedPayee.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [TrustedPayee]s in the list and returns the deleted rows.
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
  Future<List<TrustedPayee>> delete(
    _is.DatabaseSession session,
    List<TrustedPayee> rows, {
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<TrustedPayee>(
      rows,
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [TrustedPayee].
  Future<TrustedPayee> deleteRow(
    _is.DatabaseSession session,
    TrustedPayee row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<TrustedPayee>(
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
  Future<List<TrustedPayee>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<TrustedPayeeTable> where,
    _is.OrderByBuilder<TrustedPayeeTable>? orderBy,
    _is.OrderByListBuilder<TrustedPayeeTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<TrustedPayee>(
      where: where(TrustedPayee.t),
      orderBy: orderBy?.call(TrustedPayee.t),
      orderByList: orderByList?.call(TrustedPayee.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<TrustedPayeeTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<TrustedPayee>(
      where: where?.call(TrustedPayee.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [TrustedPayee] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<TrustedPayeeTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<TrustedPayee>(
      where: where(TrustedPayee.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}

class TrustedPayeeAttachRowRepository {
  const TrustedPayeeAttachRowRepository._();

  /// Creates a relation between the given [TrustedPayee] and [Household]
  /// by setting the [TrustedPayee]'s foreign key `householdId` to refer to the [Household].
  Future<void> household(
    _is.DatabaseSession session,
    TrustedPayee trustedPayee,
    _iyyunadd.Household household, {
    _is.Transaction? transaction,
  }) async {
    if (trustedPayee.id == null) {
      throw ArgumentError.notNull('trustedPayee.id');
    }
    if (household.id == null) {
      throw ArgumentError.notNull('household.id');
    }

    var $trustedPayee = trustedPayee.copyWith(householdId: household.id);
    await session.db.updateRow<TrustedPayee>(
      $trustedPayee,
      columns: [TrustedPayee.t.householdId],
      transaction: transaction,
    );
  }
}
