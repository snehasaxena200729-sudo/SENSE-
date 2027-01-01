/* AUTOMATICALLY GENERATED CODE DO NOT MODIFY */
/*   To generate run: "serverpod generate"    */

// ignore_for_file: implementation_imports
// ignore_for_file: library_private_types_in_public_api
// ignore_for_file: non_constant_identifier_names
// ignore_for_file: public_member_api_docs
// ignore_for_file: type_literal_in_constant_pattern
// ignore_for_file: use_super_parameters
// ignore_for_file: invalid_use_of_internal_member

// ignore_for_file: no_leading_underscores_for_library_prefixes
import 'dart:async' as _ida;
import 'package:serverpod/serverpod.dart' as _is;

/// One visitor's own copy of the demo home. Nobody else can see or change it.
abstract class Household
    implements _is.TableRow<int?>, _is.ProtocolSerialization {
  Household._({
    this.id,
    required this.tokenHash,
    required this.csrf,
    required this.createdAt,
    required this.lastSeenAt,
    required this.offsetMinutes,
    String? speechMode,
    String? language,
    bool? liveView,
    bool? nightlyOn,
    int? nightlyAt,
    this.layout,
  }) : speechMode = speechMode ?? 'normal',
       language = language ?? 'english',
       liveView = liveView ?? false,
       nightlyOn = nightlyOn ?? true,
       nightlyAt = nightlyAt ?? 1260;

  factory Household({
    int? id,
    required String tokenHash,
    required String csrf,
    required DateTime createdAt,
    required DateTime lastSeenAt,
    required int offsetMinutes,
    String? speechMode,
    String? language,
    bool? liveView,
    bool? nightlyOn,
    int? nightlyAt,
    String? layout,
  }) = _HouseholdImpl;

  factory Household.fromJson(Map<String, dynamic> jsonSerialization) {
    return Household(
      id: jsonSerialization['id'] as int?,
      tokenHash: jsonSerialization['tokenHash'] as String,
      csrf: jsonSerialization['csrf'] as String,
      createdAt: _is.DateTimeJsonExtension.fromJson(
        jsonSerialization['createdAt'],
      ),
      lastSeenAt: _is.DateTimeJsonExtension.fromJson(
        jsonSerialization['lastSeenAt'],
      ),
      offsetMinutes: jsonSerialization['offsetMinutes'] as int,
      speechMode: jsonSerialization['speechMode'] as String?,
      language: jsonSerialization['language'] as String?,
      liveView: jsonSerialization['liveView'] == null
          ? null
          : _is.BoolJsonExtension.fromJson(jsonSerialization['liveView']),
      nightlyOn: jsonSerialization['nightlyOn'] == null
          ? null
          : _is.BoolJsonExtension.fromJson(jsonSerialization['nightlyOn']),
      nightlyAt: jsonSerialization['nightlyAt'] as int?,
      layout: jsonSerialization['layout'] as String?,
    );
  }

  static final t = HouseholdTable();

  static const db = HouseholdRepository._();

  @override
  int? id;

  /// SHA-256 of the secret in the visitor's cookie. The secret itself is never stored.
  String tokenHash;

  /// Must come back in a header with every change, so other websites cannot make changes.
  String csrf;

  DateTime createdAt;

  DateTime lastSeenAt;

  /// Minutes the visitor's clock is ahead of UTC, so the diary's day is their day.
  int offsetMinutes;

  String speechMode;

  String language;

  bool liveView;

  bool nightlyOn;

  /// Minutes after midnight.
  int nightlyAt;

  /// The saved home map as JSON. Null: worked out from the floor plan.
  String? layout;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [Household]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  Household copyWith({
    int? id,
    String? tokenHash,
    String? csrf,
    DateTime? createdAt,
    DateTime? lastSeenAt,
    int? offsetMinutes,
    String? speechMode,
    String? language,
    bool? liveView,
    bool? nightlyOn,
    int? nightlyAt,
    String? layout,
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'Household',
      if (id != null) 'id': id,
      'tokenHash': tokenHash,
      'csrf': csrf,
      'createdAt': createdAt.toJson(),
      'lastSeenAt': lastSeenAt.toJson(),
      'offsetMinutes': offsetMinutes,
      'speechMode': speechMode,
      'language': language,
      'liveView': liveView,
      'nightlyOn': nightlyOn,
      'nightlyAt': nightlyAt,
      if (layout != null) 'layout': layout,
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static HouseholdInclude include() {
    return HouseholdInclude._();
  }

  static HouseholdIncludeList includeList({
    _is.WhereExpressionBuilder<HouseholdTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    HouseholdInclude? include,
  }) {
    return HouseholdIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _HouseholdImpl extends Household {
  _HouseholdImpl({
    int? id,
    required String tokenHash,
    required String csrf,
    required DateTime createdAt,
    required DateTime lastSeenAt,
    required int offsetMinutes,
    String? speechMode,
    String? language,
    bool? liveView,
    bool? nightlyOn,
    int? nightlyAt,
    String? layout,
  }) : super._(
         id: id,
         tokenHash: tokenHash,
         csrf: csrf,
         createdAt: createdAt,
         lastSeenAt: lastSeenAt,
         offsetMinutes: offsetMinutes,
         speechMode: speechMode,
         language: language,
         liveView: liveView,
         nightlyOn: nightlyOn,
         nightlyAt: nightlyAt,
         layout: layout,
       );

  /// Returns a shallow copy of this [Household]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  Household copyWith({
    Object? id = _Undefined,
    String? tokenHash,
    String? csrf,
    DateTime? createdAt,
    DateTime? lastSeenAt,
    int? offsetMinutes,
    String? speechMode,
    String? language,
    bool? liveView,
    bool? nightlyOn,
    int? nightlyAt,
    Object? layout = _Undefined,
  }) {
    return Household(
      id: id is int? ? id : this.id,
      tokenHash: tokenHash ?? this.tokenHash,
      csrf: csrf ?? this.csrf,
      createdAt: createdAt ?? this.createdAt,
      lastSeenAt: lastSeenAt ?? this.lastSeenAt,
      offsetMinutes: offsetMinutes ?? this.offsetMinutes,
      speechMode: speechMode ?? this.speechMode,
      language: language ?? this.language,
      liveView: liveView ?? this.liveView,
      nightlyOn: nightlyOn ?? this.nightlyOn,
      nightlyAt: nightlyAt ?? this.nightlyAt,
      layout: layout is String? ? layout : this.layout,
    );
  }
}

class HouseholdUpdateTable extends _is.UpdateTable<HouseholdTable> {
  HouseholdUpdateTable(super.table);

  _is.ColumnValue<String, String> tokenHash(String value) => _is.ColumnValue(
    table.tokenHash,
    value,
  );

  _is.ColumnValue<String, String> csrf(String value) => _is.ColumnValue(
    table.csrf,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> createdAt(DateTime value) =>
      _is.ColumnValue(
        table.createdAt,
        value,
      );

  _is.ColumnValue<DateTime, DateTime> lastSeenAt(DateTime value) =>
      _is.ColumnValue(
        table.lastSeenAt,
        value,
      );

  _is.ColumnValue<int, int> offsetMinutes(int value) => _is.ColumnValue(
    table.offsetMinutes,
    value,
  );

  _is.ColumnValue<String, String> speechMode(String value) => _is.ColumnValue(
    table.speechMode,
    value,
  );

  _is.ColumnValue<String, String> language(String value) => _is.ColumnValue(
    table.language,
    value,
  );

  _is.ColumnValue<bool, bool> liveView(bool value) => _is.ColumnValue(
    table.liveView,
    value,
  );

  _is.ColumnValue<bool, bool> nightlyOn(bool value) => _is.ColumnValue(
    table.nightlyOn,
    value,
  );

  _is.ColumnValue<int, int> nightlyAt(int value) => _is.ColumnValue(
    table.nightlyAt,
    value,
  );

  _is.ColumnValue<String, String> layout(String? value) => _is.ColumnValue(
    table.layout,
    value,
  );
}

class HouseholdTable extends _is.Table<int?> {
  HouseholdTable({super.tableRelation}) : super(tableName: 'household') {
    updateTable = HouseholdUpdateTable(this);
    tokenHash = _is.ColumnString(
      'tokenHash',
      this,
    );
    csrf = _is.ColumnString(
      'csrf',
      this,
    );
    createdAt = _is.ColumnDateTime(
      'createdAt',
      this,
    );
    lastSeenAt = _is.ColumnDateTime(
      'lastSeenAt',
      this,
    );
    offsetMinutes = _is.ColumnInt(
      'offsetMinutes',
      this,
    );
    speechMode = _is.ColumnString(
      'speechMode',
      this,
      hasDefault: true,
    );
    language = _is.ColumnString(
      'language',
      this,
      hasDefault: true,
    );
    liveView = _is.ColumnBool(
      'liveView',
      this,
      hasDefault: true,
    );
    nightlyOn = _is.ColumnBool(
      'nightlyOn',
      this,
      hasDefault: true,
    );
    nightlyAt = _is.ColumnInt(
      'nightlyAt',
      this,
      hasDefault: true,
    );
    layout = _is.ColumnString(
      'layout',
      this,
    );
  }

  late final HouseholdUpdateTable updateTable;

  /// SHA-256 of the secret in the visitor's cookie. The secret itself is never stored.
  late final _is.ColumnString tokenHash;

  /// Must come back in a header with every change, so other websites cannot make changes.
  late final _is.ColumnString csrf;

  late final _is.ColumnDateTime createdAt;

  late final _is.ColumnDateTime lastSeenAt;

  /// Minutes the visitor's clock is ahead of UTC, so the diary's day is their day.
  late final _is.ColumnInt offsetMinutes;

  late final _is.ColumnString speechMode;

  late final _is.ColumnString language;

  late final _is.ColumnBool liveView;

  late final _is.ColumnBool nightlyOn;

  /// Minutes after midnight.
  late final _is.ColumnInt nightlyAt;

  /// The saved home map as JSON. Null: worked out from the floor plan.
  late final _is.ColumnString layout;

  @override
  List<_is.Column> get columns => [
    id,
    tokenHash,
    csrf,
    createdAt,
    lastSeenAt,
    offsetMinutes,
    speechMode,
    language,
    liveView,
    nightlyOn,
    nightlyAt,
    layout,
  ];
}

class HouseholdInclude extends _is.IncludeObject {
  HouseholdInclude._();

  @override
  Map<String, _is.Include?> get includes => {};

  @override
  _is.Table<int?> get table => Household.t;
}

class HouseholdIncludeList extends _is.IncludeList {
  HouseholdIncludeList._({
    _is.WhereExpressionBuilder<HouseholdTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(Household.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => Household.t;
}

class HouseholdRepository {
  const HouseholdRepository._();

  /// Returns a list of [Household]s matching the given query parameters.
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
  Future<List<Household>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HouseholdTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    _is.Transaction? transaction,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<Household>(
      where: where?.call(Household.t),
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [Household]s matching the given query parameters every time the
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
  /// to that set. Pass [Table] instances such as `Household.t`.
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
  _ida.Stream<List<Household>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HouseholdTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<Household>(
      where: where?.call(Household.t),
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      limit: limit,
      offset: offset,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [Household] matching the given query parameters.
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
  Future<Household?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HouseholdTable>? where,
    int? offset,
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    _is.Transaction? transaction,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<Household>(
      where: where?.call(Household.t),
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      offset: offset,
      transaction: transaction,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [Household] by its [id] or null if no such row exists.
  Future<Household?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<Household>(
      id,
      transaction: transaction,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [Household]s in the list and returns the inserted rows.
  ///
  /// The returned [Household]s will have their `id` fields set.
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
  Future<List<Household>> insert(
    _is.DatabaseSession session,
    List<Household> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<Household>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [Household] and returns the inserted row.
  ///
  /// The returned [Household] will have its `id` field set.
  Future<Household> insertRow(
    _is.DatabaseSession session,
    Household row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<Household>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [Household]s in the list and returns the resulting rows.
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
  /// The returned [Household]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Household>> upsert(
    _is.DatabaseSession session,
    List<Household> rows, {
    required _is.ColumnSelections<HouseholdTable> conflictColumns,
    _is.ColumnSelections<HouseholdTable>? updateColumns,
    _is.WhereExpressionBuilder<HouseholdTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<Household>(
      rows,
      conflictColumns: conflictColumns(Household.t),
      updateColumns: updateColumns?.call(Household.t),
      updateWhere: updateWhere?.call(Household.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [Household] and returns the resulting row.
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
  /// The returned [Household] will have its `id` field set.
  Future<Household?> upsertRow(
    _is.DatabaseSession session,
    Household row, {
    required _is.ColumnSelections<HouseholdTable> conflictColumns,
    _is.ColumnSelections<HouseholdTable>? updateColumns,
    _is.WhereExpressionBuilder<HouseholdTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<Household>(
      row,
      conflictColumns: conflictColumns(Household.t),
      updateColumns: updateColumns?.call(Household.t),
      updateWhere: updateWhere?.call(Household.t),
      transaction: transaction,
    );
  }

  /// Updates all [Household]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Household>> update(
    _is.DatabaseSession session,
    List<Household> rows, {
    _is.ColumnSelections<HouseholdTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<Household>(
      rows,
      columns: columns?.call(Household.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [Household]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<Household> updateRow(
    _is.DatabaseSession session,
    Household row, {
    _is.ColumnSelections<HouseholdTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<Household>(
      row,
      columns: columns?.call(Household.t),
      transaction: transaction,
    );
  }

  /// Updates a single [Household] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<Household?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<HouseholdUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<Household>(
      id,
      columnValues: columnValues(Household.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [Household]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Household>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<HouseholdUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<HouseholdTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<Household>(
      columnValues: columnValues(Household.t.updateTable),
      where: where(Household.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [Household]s in the list and returns the deleted rows.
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
  Future<List<Household>> delete(
    _is.DatabaseSession session,
    List<Household> rows, {
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<Household>(
      rows,
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [Household].
  Future<Household> deleteRow(
    _is.DatabaseSession session,
    Household row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<Household>(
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
  Future<List<Household>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<HouseholdTable> where,
    _is.OrderByBuilder<HouseholdTable>? orderBy,
    _is.OrderByListBuilder<HouseholdTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<Household>(
      where: where(Household.t),
      orderBy: orderBy?.call(Household.t),
      orderByList: orderByList?.call(Household.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<HouseholdTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<Household>(
      where: where?.call(Household.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [Household] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<HouseholdTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<Household>(
      where: where(Household.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}
