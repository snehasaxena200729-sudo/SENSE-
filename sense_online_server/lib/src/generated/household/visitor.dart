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

/// A face SENSE did not know, waiting for a name or already named.
abstract class Visitor
    implements _is.TableRow<int?>, _is.ProtocolSerialization {
  Visitor._({
    this.id,
    required this.householdId,
    this.household,
    required this.number,
    required this.firstSeenAt,
    required this.lastSeenAt,
    required this.room,
    required this.portrait,
    required this.faceSamples,
    required this.sightings,
    this.identifiedName,
    this.looksLikeVisitor,
    this.looksLikePerson,
    this.likeness,
  });

  factory Visitor({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required int number,
    required DateTime firstSeenAt,
    required DateTime lastSeenAt,
    required String room,
    required int portrait,
    required int faceSamples,
    required int sightings,
    String? identifiedName,
    int? looksLikeVisitor,
    String? looksLikePerson,
    double? likeness,
  }) = _VisitorImpl;

  factory Visitor.fromJson(Map<String, dynamic> jsonSerialization) {
    return Visitor(
      id: jsonSerialization['id'] as int?,
      householdId: jsonSerialization['householdId'] as int,
      household: jsonSerialization['household'] == null
          ? null
          : _itpiqesk.Protocol().deserialize<_iyyunadd.Household>(
              jsonSerialization['household'],
            ),
      number: jsonSerialization['number'] as int,
      firstSeenAt: _is.DateTimeJsonExtension.fromJson(
        jsonSerialization['firstSeenAt'],
      ),
      lastSeenAt: _is.DateTimeJsonExtension.fromJson(
        jsonSerialization['lastSeenAt'],
      ),
      room: jsonSerialization['room'] as String,
      portrait: jsonSerialization['portrait'] as int,
      faceSamples: jsonSerialization['faceSamples'] as int,
      sightings: jsonSerialization['sightings'] as int,
      identifiedName: jsonSerialization['identifiedName'] as String?,
      looksLikeVisitor: jsonSerialization['looksLikeVisitor'] as int?,
      looksLikePerson: jsonSerialization['looksLikePerson'] as String?,
      likeness: (jsonSerialization['likeness'] as num?)?.toDouble(),
    );
  }

  static final t = VisitorTable();

  static const db = VisitorRepository._();

  @override
  int? id;

  int householdId;

  _iyyunadd.Household? household;

  /// Counts from 1 in each household.
  int number;

  DateTime firstSeenAt;

  DateTime lastSeenAt;

  String room;

  int portrait;

  int faceSamples;

  int sightings;

  String? identifiedName;

  /// Another visitor's number, or a person's name, whose face is alike.
  int? looksLikeVisitor;

  String? looksLikePerson;

  double? likeness;

  @override
  _is.Table<int?> get table => t;

  /// Returns a shallow copy of this [Visitor]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  Visitor copyWith({
    int? id,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedVisitor$household(),
    int? number,
    DateTime? firstSeenAt,
    DateTime? lastSeenAt,
    String? room,
    int? portrait,
    int? faceSamples,
    int? sightings,
    String? identifiedName,
    int? looksLikeVisitor,
    String? looksLikePerson,
    double? likeness,
  });
  @override
  Map<String, dynamic> toJson() {
    return {
      '__className__': 'Visitor',
      if (id != null) 'id': id,
      'householdId': householdId,
      if (household != null) 'household': household?.toJson(),
      'number': number,
      'firstSeenAt': firstSeenAt.toJson(),
      'lastSeenAt': lastSeenAt.toJson(),
      'room': room,
      'portrait': portrait,
      'faceSamples': faceSamples,
      'sightings': sightings,
      if (identifiedName != null) 'identifiedName': identifiedName,
      if (looksLikeVisitor != null) 'looksLikeVisitor': looksLikeVisitor,
      if (looksLikePerson != null) 'looksLikePerson': looksLikePerson,
      if (likeness != null) 'likeness': likeness,
    };
  }

  @override
  Map<String, dynamic> toJsonForProtocol() {
    return {};
  }

  static VisitorInclude include({_iyyunadd.HouseholdInclude? household}) {
    return VisitorInclude._(household: household);
  }

  static VisitorIncludeList includeList({
    _is.WhereExpressionBuilder<VisitorTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    VisitorInclude? include,
  }) {
    return VisitorIncludeList._(
      where: where,
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      include: include,
    );
  }

  @override
  String toString() {
    return _is.SerializationManager.encode(this);
  }
}

class _Undefined {}

class _UndefinedVisitor$household extends _is.UndefinedSentinel
    implements _iyyunadd.Household {
  const _UndefinedVisitor$household();
}

class _VisitorImpl extends Visitor {
  _VisitorImpl({
    int? id,
    required int householdId,
    _iyyunadd.Household? household,
    required int number,
    required DateTime firstSeenAt,
    required DateTime lastSeenAt,
    required String room,
    required int portrait,
    required int faceSamples,
    required int sightings,
    String? identifiedName,
    int? looksLikeVisitor,
    String? looksLikePerson,
    double? likeness,
  }) : super._(
         id: id,
         householdId: householdId,
         household: household,
         number: number,
         firstSeenAt: firstSeenAt,
         lastSeenAt: lastSeenAt,
         room: room,
         portrait: portrait,
         faceSamples: faceSamples,
         sightings: sightings,
         identifiedName: identifiedName,
         looksLikeVisitor: looksLikeVisitor,
         looksLikePerson: looksLikePerson,
         likeness: likeness,
       );

  /// Returns a shallow copy of this [Visitor]
  /// with some or all fields replaced by the given arguments.
  @_is.useResult
  @override
  Visitor copyWith({
    Object? id = _Undefined,
    int? householdId,
    _iyyunadd.Household? household = const _UndefinedVisitor$household(),
    int? number,
    DateTime? firstSeenAt,
    DateTime? lastSeenAt,
    String? room,
    int? portrait,
    int? faceSamples,
    int? sightings,
    Object? identifiedName = _Undefined,
    Object? looksLikeVisitor = _Undefined,
    Object? looksLikePerson = _Undefined,
    Object? likeness = _Undefined,
  }) {
    return Visitor(
      id: id is int? ? id : this.id,
      householdId: householdId ?? this.householdId,
      household: household is _is.UndefinedSentinel
          ? this.household?.copyWith()
          : household,
      number: number ?? this.number,
      firstSeenAt: firstSeenAt ?? this.firstSeenAt,
      lastSeenAt: lastSeenAt ?? this.lastSeenAt,
      room: room ?? this.room,
      portrait: portrait ?? this.portrait,
      faceSamples: faceSamples ?? this.faceSamples,
      sightings: sightings ?? this.sightings,
      identifiedName: identifiedName is String?
          ? identifiedName
          : this.identifiedName,
      looksLikeVisitor: looksLikeVisitor is int?
          ? looksLikeVisitor
          : this.looksLikeVisitor,
      looksLikePerson: looksLikePerson is String?
          ? looksLikePerson
          : this.looksLikePerson,
      likeness: likeness is double? ? likeness : this.likeness,
    );
  }
}

class VisitorUpdateTable extends _is.UpdateTable<VisitorTable> {
  VisitorUpdateTable(super.table);

  _is.ColumnValue<int, int> householdId(int value) => _is.ColumnValue(
    table.householdId,
    value,
  );

  _is.ColumnValue<int, int> number(int value) => _is.ColumnValue(
    table.number,
    value,
  );

  _is.ColumnValue<DateTime, DateTime> firstSeenAt(DateTime value) =>
      _is.ColumnValue(
        table.firstSeenAt,
        value,
      );

  _is.ColumnValue<DateTime, DateTime> lastSeenAt(DateTime value) =>
      _is.ColumnValue(
        table.lastSeenAt,
        value,
      );

  _is.ColumnValue<String, String> room(String value) => _is.ColumnValue(
    table.room,
    value,
  );

  _is.ColumnValue<int, int> portrait(int value) => _is.ColumnValue(
    table.portrait,
    value,
  );

  _is.ColumnValue<int, int> faceSamples(int value) => _is.ColumnValue(
    table.faceSamples,
    value,
  );

  _is.ColumnValue<int, int> sightings(int value) => _is.ColumnValue(
    table.sightings,
    value,
  );

  _is.ColumnValue<String, String> identifiedName(String? value) =>
      _is.ColumnValue(
        table.identifiedName,
        value,
      );

  _is.ColumnValue<int, int> looksLikeVisitor(int? value) => _is.ColumnValue(
    table.looksLikeVisitor,
    value,
  );

  _is.ColumnValue<String, String> looksLikePerson(String? value) =>
      _is.ColumnValue(
        table.looksLikePerson,
        value,
      );

  _is.ColumnValue<double, double> likeness(double? value) => _is.ColumnValue(
    table.likeness,
    value,
  );
}

class VisitorTable extends _is.Table<int?> {
  VisitorTable({super.tableRelation}) : super(tableName: 'visitor') {
    updateTable = VisitorUpdateTable(this);
    householdId = _is.ColumnInt(
      'householdId',
      this,
    );
    number = _is.ColumnInt(
      'number',
      this,
    );
    firstSeenAt = _is.ColumnDateTime(
      'firstSeenAt',
      this,
    );
    lastSeenAt = _is.ColumnDateTime(
      'lastSeenAt',
      this,
    );
    room = _is.ColumnString(
      'room',
      this,
    );
    portrait = _is.ColumnInt(
      'portrait',
      this,
    );
    faceSamples = _is.ColumnInt(
      'faceSamples',
      this,
    );
    sightings = _is.ColumnInt(
      'sightings',
      this,
    );
    identifiedName = _is.ColumnString(
      'identifiedName',
      this,
    );
    looksLikeVisitor = _is.ColumnInt(
      'looksLikeVisitor',
      this,
    );
    looksLikePerson = _is.ColumnString(
      'looksLikePerson',
      this,
    );
    likeness = _is.ColumnDouble(
      'likeness',
      this,
    );
  }

  late final VisitorUpdateTable updateTable;

  late final _is.ColumnInt householdId;

  _iyyunadd.HouseholdTable? _household;

  /// Counts from 1 in each household.
  late final _is.ColumnInt number;

  late final _is.ColumnDateTime firstSeenAt;

  late final _is.ColumnDateTime lastSeenAt;

  late final _is.ColumnString room;

  late final _is.ColumnInt portrait;

  late final _is.ColumnInt faceSamples;

  late final _is.ColumnInt sightings;

  late final _is.ColumnString identifiedName;

  /// Another visitor's number, or a person's name, whose face is alike.
  late final _is.ColumnInt looksLikeVisitor;

  late final _is.ColumnString looksLikePerson;

  late final _is.ColumnDouble likeness;

  _iyyunadd.HouseholdTable get household {
    if (_household != null) return _household!;
    _household = _is.createRelationTable(
      relationFieldName: 'household',
      field: Visitor.t.householdId,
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
    number,
    firstSeenAt,
    lastSeenAt,
    room,
    portrait,
    faceSamples,
    sightings,
    identifiedName,
    looksLikeVisitor,
    looksLikePerson,
    likeness,
  ];

  @override
  _is.Table? getRelationTable(String relationField) {
    if (relationField == 'household') {
      return household;
    }
    return null;
  }
}

class VisitorInclude extends _is.IncludeObject {
  VisitorInclude._({_iyyunadd.HouseholdInclude? household}) {
    _household = household;
  }

  _iyyunadd.HouseholdInclude? _household;

  @override
  Map<String, _is.Include?> get includes => {'household': _household};

  @override
  _is.Table<int?> get table => Visitor.t;
}

class VisitorIncludeList extends _is.IncludeList {
  VisitorIncludeList._({
    _is.WhereExpressionBuilder<VisitorTable>? where,
    super.limit,
    super.offset,
    super.orderBy,
    super.orderByList,
    super.include,
  }) {
    super.where = where?.call(Visitor.t);
  }

  @override
  Map<String, _is.Include?> get includes => include?.includes ?? {};

  @override
  _is.Table<int?> get table => Visitor.t;
}

class VisitorRepository {
  const VisitorRepository._();

  final attachRow = const VisitorAttachRowRepository._();

  /// Returns a list of [Visitor]s matching the given query parameters.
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
  Future<List<Visitor>> find(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<VisitorTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    _is.Transaction? transaction,
    VisitorInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.find<Visitor>(
      where: where?.call(Visitor.t),
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      limit: limit,
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Emits [Visitor]s matching the given query parameters every time the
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
  /// to that set. Pass [Table] instances such as `Visitor.t`.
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
  _ida.Stream<List<Visitor>> watch(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<VisitorTable>? where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    VisitorInclude? include,
    Duration? throttle = const Duration(milliseconds: 30),
    Iterable<_is.Table>? alsoTriggerOnTables,
  }) {
    return session.db.watch<Visitor>(
      where: where?.call(Visitor.t),
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      limit: limit,
      offset: offset,
      include: include,
      throttle: throttle,
      alsoTriggerOnTables: alsoTriggerOnTables,
    );
  }

  /// Returns the first matching [Visitor] matching the given query parameters.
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
  Future<Visitor?> findFirstRow(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<VisitorTable>? where,
    int? offset,
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    _is.Transaction? transaction,
    VisitorInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findFirstRow<Visitor>(
      where: where?.call(Visitor.t),
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      offset: offset,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Finds a single [Visitor] by its [id] or null if no such row exists.
  Future<Visitor?> findById(
    _is.DatabaseSession session,
    int id, {
    _is.Transaction? transaction,
    VisitorInclude? include,
    _is.LockMode? lockMode,
    _is.LockBehavior? lockBehavior,
  }) async {
    return session.db.findById<Visitor>(
      id,
      transaction: transaction,
      include: include,
      lockMode: lockMode,
      lockBehavior: lockBehavior,
    );
  }

  /// Inserts all [Visitor]s in the list and returns the inserted rows.
  ///
  /// The returned [Visitor]s will have their `id` fields set.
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
  Future<List<Visitor>> insert(
    _is.DatabaseSession session,
    List<Visitor> rows, {
    _is.Transaction? transaction,
    bool ignoreConflicts = false,
    bool noReturn = false,
  }) async {
    return session.db.insert<Visitor>(
      rows,
      transaction: transaction,
      ignoreConflicts: ignoreConflicts,
      noReturn: noReturn,
    );
  }

  /// Inserts a single [Visitor] and returns the inserted row.
  ///
  /// The returned [Visitor] will have its `id` field set.
  Future<Visitor> insertRow(
    _is.DatabaseSession session,
    Visitor row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.insertRow<Visitor>(
      row,
      transaction: transaction,
    );
  }

  /// Upserts all [Visitor]s in the list and returns the resulting rows.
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
  /// The returned [Visitor]s will have their `id` fields set.
  ///
  /// This is an atomic operation, meaning that if one of the rows fails,
  /// none of the rows will be affected.
  ///
  /// If [noReturn] is set to `true`, the resulting rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Visitor>> upsert(
    _is.DatabaseSession session,
    List<Visitor> rows, {
    required _is.ColumnSelections<VisitorTable> conflictColumns,
    _is.ColumnSelections<VisitorTable>? updateColumns,
    _is.WhereExpressionBuilder<VisitorTable>? updateWhere,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.upsert<Visitor>(
      rows,
      conflictColumns: conflictColumns(Visitor.t),
      updateColumns: updateColumns?.call(Visitor.t),
      updateWhere: updateWhere?.call(Visitor.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Upserts a single [Visitor] and returns the resulting row.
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
  /// The returned [Visitor] will have its `id` field set.
  Future<Visitor?> upsertRow(
    _is.DatabaseSession session,
    Visitor row, {
    required _is.ColumnSelections<VisitorTable> conflictColumns,
    _is.ColumnSelections<VisitorTable>? updateColumns,
    _is.WhereExpressionBuilder<VisitorTable>? updateWhere,
    _is.Transaction? transaction,
  }) async {
    return session.db.upsertRow<Visitor>(
      row,
      conflictColumns: conflictColumns(Visitor.t),
      updateColumns: updateColumns?.call(Visitor.t),
      updateWhere: updateWhere?.call(Visitor.t),
      transaction: transaction,
    );
  }

  /// Updates all [Visitor]s in the list and returns the updated rows. If
  /// [columns] is provided, only those columns will be updated. Defaults to
  /// all columns.
  /// This is an atomic operation, meaning that if one of the rows fails to
  /// update, none of the rows will be updated.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Visitor>> update(
    _is.DatabaseSession session,
    List<Visitor> rows, {
    _is.ColumnSelections<VisitorTable>? columns,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.update<Visitor>(
      rows,
      columns: columns?.call(Visitor.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Updates a single [Visitor]. The row needs to have its id set.
  /// Optionally, a list of [columns] can be provided to only update those
  /// columns. Defaults to all columns.
  Future<Visitor> updateRow(
    _is.DatabaseSession session,
    Visitor row, {
    _is.ColumnSelections<VisitorTable>? columns,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateRow<Visitor>(
      row,
      columns: columns?.call(Visitor.t),
      transaction: transaction,
    );
  }

  /// Updates a single [Visitor] by its [id] with the specified [columnValues].
  /// Returns the updated row or null if no row with the given id exists.
  Future<Visitor?> updateById(
    _is.DatabaseSession session,
    int id, {
    required _is.ColumnValueListBuilder<VisitorUpdateTable> columnValues,
    _is.Transaction? transaction,
  }) async {
    return session.db.updateById<Visitor>(
      id,
      columnValues: columnValues(Visitor.t.updateTable),
      transaction: transaction,
    );
  }

  /// Updates all [Visitor]s matching the [where] expression with the specified [columnValues].
  /// Returns the list of updated rows.
  ///
  /// If [noReturn] is set to `true`, the updated rows are not read back from
  /// the database and an empty list is returned. This avoids the overhead of
  /// transferring and deserializing the rows when the result is not needed.
  Future<List<Visitor>> updateWhere(
    _is.DatabaseSession session, {
    required _is.ColumnValueListBuilder<VisitorUpdateTable> columnValues,
    required _is.WhereExpressionBuilder<VisitorTable> where,
    int? limit,
    int? offset,
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.updateWhere<Visitor>(
      columnValues: columnValues(Visitor.t.updateTable),
      where: where(Visitor.t),
      limit: limit,
      offset: offset,
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes all [Visitor]s in the list and returns the deleted rows.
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
  Future<List<Visitor>> delete(
    _is.DatabaseSession session,
    List<Visitor> rows, {
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.delete<Visitor>(
      rows,
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Deletes a single [Visitor].
  Future<Visitor> deleteRow(
    _is.DatabaseSession session,
    Visitor row, {
    _is.Transaction? transaction,
  }) async {
    return session.db.deleteRow<Visitor>(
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
  Future<List<Visitor>> deleteWhere(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<VisitorTable> where,
    _is.OrderByBuilder<VisitorTable>? orderBy,
    _is.OrderByListBuilder<VisitorTable>? orderByList,
    _is.Transaction? transaction,
    bool noReturn = false,
  }) async {
    return session.db.deleteWhere<Visitor>(
      where: where(Visitor.t),
      orderBy: orderBy?.call(Visitor.t),
      orderByList: orderByList?.call(Visitor.t),
      transaction: transaction,
      noReturn: noReturn,
    );
  }

  /// Counts the number of rows matching the [where] expression. If omitted,
  /// will return the count of all rows in the table.
  Future<int> count(
    _is.DatabaseSession session, {
    _is.WhereExpressionBuilder<VisitorTable>? where,
    int? limit,
    _is.Transaction? transaction,
  }) async {
    return session.db.count<Visitor>(
      where: where?.call(Visitor.t),
      limit: limit,
      transaction: transaction,
    );
  }

  /// Acquires row-level locks on [Visitor] rows matching the [where] expression.
  Future<void> lockRows(
    _is.DatabaseSession session, {
    required _is.WhereExpressionBuilder<VisitorTable> where,
    required _is.LockMode lockMode,
    required _is.Transaction transaction,
    _is.LockBehavior lockBehavior = _is.LockBehavior.wait,
  }) async {
    return session.db.lockRows<Visitor>(
      where: where(Visitor.t),
      lockMode: lockMode,
      lockBehavior: lockBehavior,
      transaction: transaction,
    );
  }
}

class VisitorAttachRowRepository {
  const VisitorAttachRowRepository._();

  /// Creates a relation between the given [Visitor] and [Household]
  /// by setting the [Visitor]'s foreign key `householdId` to refer to the [Household].
  Future<void> household(
    _is.DatabaseSession session,
    Visitor visitor,
    _iyyunadd.Household household, {
    _is.Transaction? transaction,
  }) async {
    if (visitor.id == null) {
      throw ArgumentError.notNull('visitor.id');
    }
    if (household.id == null) {
      throw ArgumentError.notNull('household.id');
    }

    var $visitor = visitor.copyWith(householdId: household.id);
    await session.db.updateRow<Visitor>(
      $visitor,
      columns: [Visitor.t.householdId],
      transaction: transaction,
    );
  }
}
