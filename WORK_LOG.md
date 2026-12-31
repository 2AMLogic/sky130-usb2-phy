# Work Log

Chronological record of merged PRs and closed issues, maintained automatically
by the Guide triage agent. Newest entries first.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)
- [2026-08](work_log/WORK_LOG_2026-08.md)

## Entries

### 2026-12-31

- **PR #1668**: Remove the analog evidence lint's integrity re-exports
- **PR #1652**: Render the differential PEX stimulus from the sensitivity deck
- **Issue #1657** (closed): Remove the analog evidence lint's integrity re-exports
- **Issue #1517** (closed): Remove the temporary stage mapping from UTMI post-layout evidence lint
- **Issue #1516** (closed): Use one status map for UTMI post-layout stage attempts
- **Issue #1641** (closed): Render the differential PEX stimulus from the sensitivity deck

### 2026-12-30

- **PR #1651**: Resolve both PVT matrix files through the approved catalog
- **PR #1643**: Share the real-top identity check between the physical and post-layout record lints
- **PR #1532**: Run the complete UTMI port-level suite once after layout
- **PR #1647**: Share the stimulus cards across the single-ended receiver decks
- **PR #1633**: refactor: share SKY130 ERC isolation definitions
- **PR #1648**: Preserve PVT netlist snapshots on late collisions
- **PR #1635**: flow: store parsed request values directly in the linter
- **PR #1644**: refactor(flow): use one formatter for flow record metadata comments
- **PR #1642**: Use the retained launch bytes for UTMI STA and DRC record metadata
- **PR #1631**: Archive the original KLT stderr transcript
- **PR #1639**: sim: refresh the DUT shims named by the PEX decks
- **PR #1640**: Build finite PEX comparison rows before appending
- **PR #1638**: Share the stored evidence section in PVT and Monte Carlo records
- **PR #1637**: Resolve the simulation record matrix ID once in render_record
- **PR #1634**: Share the toolchain provenance section in UTMI record writers
- **PR #1636**: Generate D+ pull-up PEX probes from the nominal tolerance bench
- **PR #1632**: refactor: require explicit report names for cited_artifacts
- **PR #1613**: refactor(sim): use the staged .request.json basename for mismatch batch submission and lookup
- **PR #1539**: Remove XcvrSelect from the full-speed UTMI interface
- **PR #1585**: Remove repeated entry validation from the artifact duplicate scan
- **PR #1602**: Share the committed UTMI SPEF and SDF paths
- **PR #1614**: Use one grader result and tier summary in the signoff CLI
- **PR #1615**: refactor: reuse the artifact-path projection in UTMI record lint
- **PR #1611**: Read the receiver snapshot fixture paths from its testbench
- **PR #1616**: Compute supersession once per flow record
- **PR #1617**: Share the curated LVS request basename across analog checks
- **PR #1612**: refactor(flow): pass the routed DEF between UTMI sweep corners in memory
- **PR #1601**: Generate differential receiver PEX probes from the sensitivity bench
- **PR #1609**: Share the SKY130 ngspice model identity across simulation harnesses
- **PR #1610**: refactor: share UTMI clock port names across flow checks
- **PR #1580**: refactor: move shared timing predicates out of the flow record linter
- **PR #1595**: Set JSON output once in the analog leaf check runner
- **PR #1597**: fix: use declared netlist paths for receiver testbench decks
- **PR #1582**: Use one writer for physical stage inputs
- **PR #1592**: Derive LVS warning rows and supply pairings in one module
- **PR #1589**: Count receiver test J runs using the packet field boundaries
- **PR #1583**: Use shared UTMI physical report filenames in digital signoff
- **Issue #1627** (closed): Resolve both PVT matrix files through the approved catalog
- **Issue #1625** (closed): Share the real-top identity check between the physical and post-layout record lints
- **Issue #980** (closed): Move the two register-reading tests out of the UTMI top suite: at least one fails in all 32 netlist reports, and each post-layout run simulates the suite twice to excuse them
- **Issue #1626** (closed): Share the stimulus cards across the single-ended receiver decks
- **Issue #1606** (closed): Use one definition for SKY130 ERC isolation layers and work item
- **Issue #1623** (closed): Share exclusive netlist snapshot creation between PVT and PEX
- **Issue #1624** (closed): Store parsed request values directly in the flow linter
- **Issue #1630** (closed): Use one formatter for flow record metadata comments
- **Issue #1622** (closed): Use the retained launch bytes for UTMI STA and DRC record metadata
- **Issue #1620** (closed): Archive the original KLT stderr transcript
- **Issue #1621** (closed): Refresh the DUT shims named by the PEX decks
- **Issue #1629** (closed): Build each finite PEX comparison row before appending it
- **Issue #1628** (closed): Share the stored evidence section in PVT and Monte Carlo records
- **Issue #1618** (closed): Resolve the simulation record matrix ID once in render_record
- **Issue #1607** (closed): Share the toolchain provenance section in UTMI record writers
- **Issue #1619** (closed): Generate D+ pull-up PEX probes from the nominal tolerance bench
- **Issue #1608** (closed): Require explicit report names for cited_artifacts
- **Issue #1598** (closed): Use the staged .request.json basename for mismatch batch submission and lookup
- **Issue #1077** (closed): Remove the unused XcvrSelect input from usb_utmi_top (DR-0014 Decision 4, awaiting ratification)
- **Issue #1569** (closed): Remove repeated entry validation from the artifact duplicate scan
- **Issue #1579** (closed): Share the committed UTMI SPEF and SDF paths across the writer and evidence checks
- **Issue #1604** (closed): Use one grader result and tier summary in the signoff CLI
- **Issue #1593** (closed): Reuse the artifact-path projection in UTMI record lint
- **Issue #1596** (closed): Read the receiver snapshot fixture paths from its testbench
- **Issue #1603** (closed): Pass one supersession flag to the flow record checks
- **Issue #1591** (closed): Declare request-lvs-curated.json once for the five layout leaves
- **Issue #1599** (closed): Pass the routed DEF directly between UTMI sweep corners
- **Issue #1588** (closed): Generate differential receiver PEX probes from the sensitivity bench
- **Issue #1605** (closed): Declare the SKY130 ngspice model library once for PVT and Monte Carlo
- **Issue #1600** (closed): Drop duplicate clk_144 and clk_utmi declarations from UTMI flow checks
- **Issue #1558** (closed): Move shared timing predicates out of the flow record linter
- **Issue #1590** (closed): Select digital item 7 artifact rows in one pass
- **Issue #1555** (closed): Set JSON output once in the analog leaf check runner
- **Issue #1563** (closed): Use the declared netlist path for generated receiver testbench decks
- **Issue #1565** (closed): Route PAR, extraction and LVS through write_input
- **Issue #1573** (closed): Derive LVS warning rows and supply pairings in one module
- **Issue #1572** (closed): Count receiver test J runs using the packet field boundaries
- **Issue #1562** (closed): Use the shared UTMI physical report names in digital signoff
- **Issue #1566** (closed): Use the actual archive path in the synthesis FV request citation
- **PR #1584**: Use the actual archive path in the synthesis FV request citation
- **Issue #1560** (closed): Drop the stale claim in flow/README.md that the UTMI stub cocotb suite is still kept
- **PR #1575**: Drop the stale claim in flow/README.md that the UTMI stub cocotb suite is still kept
- **Issue #1564** (closed): Use the optional report path as the sole availability check in mismatch --from-work collection
- **PR #1576**: refactor(sim): use the optional report path as the sole availability check in mismatch --from-work collection
- **Issue #1561** (closed): Keep the UTMI dry run independent of previous corner summaries
- **PR #1577**: Keep the UTMI dry run independent of previous corner summaries
- **Issue #1574** (closed): Pin retained UTMI physical JSON from the bytes the publisher writes
- **PR #1587**: fix(flow): pin retained UTMI physical JSON from the written bytes
- **Issue #1567** (closed): Share the prior and new klt version comparison in Rule 8f
- **PR #1578**: Share the prior/new klt version comparison in Rule 8f
- **Issue #1570** (closed): Publish the batch envelopes used by the Monte Carlo runner
- **PR #1586**: Publish the batch envelopes used by the Monte Carlo runner
- **Issue #1502** (closed): Size the RX framer watchdog counter from its cycle limit
- **PR #1568**: Size the RX framer watchdog counter from its cycle limit
- **Issue #1528** (closed): Set the UTMI timing DEF once at stage launch
- **PR #1537**: Set the UTMI timing DEF once at stage launch
- **Issue #1520** (closed): Share the 14 ns RX transition sweep across sampler modes
- **PR #1544**: refactor: share the 14 ns RX transition sweep across sampler modes
- **Issue #1535** (closed): Remove unused descriptions from the routed layout copy table
- **PR #1549**: refactor: name the layout-of-record outputs once, by role
- **Issue #1533** (closed): Generate single-ended receiver PEX probes from the schematic bench
- **PR #1545**: refactor: derive receiver PEX probes from the schematic bench
- **Issue #1534** (closed): Read the three PEX equivalence test reports from the leaf bench configurations
- **PR #1559**: test(sim): read PEX equivalence references from the leaf bench configs
- **Issue #1519** (closed): Scan the flow record fixtures once per multi-input freshness test
- **PR #1553**: Scan flow record citations once per freshness test
- **Issue #1526** (closed): Remove duplicate design.sources type checks from flow lint
- **PR #1554**: Remove duplicate design.sources type checks from flow lint
- **Issue #1538** (closed): Derive recognized templates and PDK coverage from required_requests()
- **PR #1551**: refactor(flow): use the request catalog for stray files and PDK checks
- **Issue #1521** (closed): Build scratch summary file links from completed envelopes
- **PR #1548**: refactor: derive UTMI summary file links from recorded stages
- **Issue #1381** (closed): Derive the USB packet parser’s EOP length from EOP_STATES
- **PR #1452**: refactor(verification): derive the USB parser's EOP length from EOP_STATES
- **Issue #1522** (closed): Share one signoff test body for malformed physical artifact rows
- **PR #1556**: Share one signoff test body for malformed physical artifact rows
- **Issue #1531** (closed): Share the uncited evidence scan across corner and Monte Carlo lints
- **PR #1546**: Share the uncited evidence scan across corner and Monte Carlo lints
- **Issue #1518** (closed): Share UTMI physical report and request filenames between the driver and flow lint
- **PR #1552**: refactor: share UTMI physical report and request filenames between the driver and flow lint
- **Issue #1512** (closed): Define flow record schema and kind names once
- **PR #1542**: Share flow record schema and kind identifiers
- **Issue #1514** (closed): Reuse the signoff grader version across CLI repair hints
- **PR #1547**: signoff: reuse one grader version across CLI repair hints
- **Issue #1048** (closed): Remove the utmi_stub cocotb smoke test: the real RTL suites exercise the same simulation harness
- **Issue #1094** (closed): Drop the historical Markdown output path from the simulation record writers
- **Issue #1083** (closed): Remove the scratch reload of UTMI physical STA and DRC inputs
- **Issue #1042** (closed): Remove the synthesis corner override left by the retired UTMI stub driver
- **Issue #1071** (closed): Run PEX snapshot regressions through the CI manifest check and remove their adapter
- **Issue #1513** (closed): Derive D+ pull-up load bench names for row 6-14 from the renderer
- **PR #1540**: Derive D+ pull-up limit mappings from the rendered host loads
- **Issue #1530** (closed): Share the committed evidence resealing helper across simulation lint tests
- **PR #1541**: Share scratch evidence resealing across simulation lint tests
- **Issue #1536** (closed): Stage the PVT deck at the filename in the generated request
- **PR #1543**: fix(sim): stage the PVT deck at the requested filename
- **PR #1529**: Retire the UTMI stub cocotb smoke test
- **PR #1525**: sim: drop the historical Markdown output path from the record writers
- **PR #1527**: fix: publish UTMI STA and DRC inputs captured at launch
- **PR #1524**: Remove the synthesis corner override left by the retired UTMI stub driver
- **PR #1523**: test(sim): run PEX snapshots through the CI manifest check
- **Issue #1379** (closed): Reuse bits_of_int for CRC5 and CRC16 wire encoding
- **PR #1400**: Reuse bits_of_int for CRC5 and CRC16 wire encoding
- **Issue #1497** (closed): Read receiver skew probe cases and windows from the pad-crossover cards
- **PR #1507**: fix: discover receiver skew sets and windows from pad cards
- **Issue #1491** (closed): Use the written bytes to cite UTMI synthesis artifacts
- **PR #1504**: Cite UTMI synthesis artifacts from the bytes written
- **Issue #1460** (closed): Derive the analog native report citation pin once
- **PR #1479**: Reuse the citation pin for native analog report checks
- **Issue #1493** (closed): Share the D+ and D− physical-check settings
- **PR #1510**: Share physical-check settings for the D+ and D− receivers
- **Issue #1466** (closed): Print flow lint findings and warnings through one formatter
- **PR #1485**: Print flow lint findings and warnings through one formatter
- **Issue #1499** (closed): Use stage keys for UTMI post-layout evidence filenames
- **PR #1509**: Use stage keys for UTMI post-layout evidence filenames
- **Issue #1496** (closed): Use the validated PVT point count in the matrix loader and listing
- **PR #1505**: sim: use the validated PVT point count in the matrix loader and listing
- **Issue #1462** (closed): Remove the unused root argument from _item7_envelope_rel in signoff tests
- **PR #1472**: test(signoff): drop unused root argument from item 7 envelope helper
- **Issue #1482** (closed): Keep the PVT ngspice log collection inside the recording path
- **PR #1503**: Keep the PVT ngspice log collection inside the recording path
- **Issue #1492** (closed): Skip synthetic PEX envelopes in tests that reject before submission
- **PR #1501**: test: skip unused PEX envelopes in pre-submission rejection cases
- **PR #1500**: docs: Guide document maintenance update
- **Issue #1464** (closed): Derive receiver edge-skew limit names from the testbench generator
- **PR #1475**: refactor: share receiver skew offset names with spec limits
- **Issue #1450** (closed): Pass the received bits directly to USB packet CRC residue checks
- **PR #1495**: refactor: reuse received bits for USB packet CRC checks
- **Issue #1458** (closed): Derive the PEX equivalence result from its diagnostic rows
- **PR #1477**: Derive PEX equivalence from diagnostic row verdicts
- **Issue #1489** (closed): Share the maximum stuffed field length between TX capture and the RX watchdog test
- **Issue #1465** (closed): Share prefixed SHA-256 helpers between flow records and signoff
- **PR #1490**: Share prefixed SHA-256 helpers between flow records and signoff
- **Issue #1441** (closed): Share analog citation list validation in the item 5 and 6 signoff checks
- **PR #1473**: Share analog citation list validation in signoff checks
- **Issue #1487** (closed): Drop seven never-passed parameters from the USB FS scenario builders
- **Issue #1494** (closed): Drop the never-passed initial line state from SplitReceiverTransceiver
- **Issue #1478** (closed): Require the nominal deck cache in mismatch build_body so paired tests share one source read
- **PR #1483**: Require the nominal deck cache in mismatch build_body
- **Issue #1459** (closed): Remove unused RBASE bounds from the D+ pull-up layout generator
- **PR #1481**: Remove unused RBASE bounds from the D+ pull-up layout generator
- **Issue #1470** (closed): Format simulation artifact manifest citations in one place
- **PR #1488**: refactor(sim): share the artifact manifest citation formatter
- **Issue #1455** (closed): Share analog layout report filenames between the writer and evidence gates
- **PR #1484**: Share analog layout report filenames across evidence checks
- **Issue #1463** (closed): Scan stored Monte Carlo manifest names once per coverage check
- **PR #1474**: Scan stored Monte Carlo manifest names once per coverage check
- **Issue #1453** (closed): Derive generated V(DP) measurement names from the trim declaration
- **PR #1480**: Derive pull-up voltage measurement names from the trim declaration
- **Issue #1456** (closed): Inline committed_source_digest in the shared source freshness test
- **PR #1467**: Inline committed_source_digest in the shared source freshness test
- **Issue #1454** (closed): Derive PVT corner and run verdicts from grading diagnostics
- **PR #1476**: Derive PVT corner and run verdicts from grading diagnostics
- **Issue #1444** (closed): Drop the per-experiment text cache from flow lint
- **PR #1469**: Drop the per-experiment decoded text cache from flow lint
- **Issue #1442** (closed): Declare each PEX output filename once
- **PR #1471**: Declare each PEX output filename once
- **Issue #1440** (closed): Remove the upload-time reread of Monte Carlo campaign reports
- **PR #1468**: Remove the upload-time reread of Monte Carlo campaign reports
- **Issue #1390** (closed): Archive the inputs already written for Monte Carlo yield grading
- **PR #1414**: fix: archive mismatch yield inputs as written for grading
- **Issue #1418** (closed): Reuse the split receiver’s picosecond wait in the RX packet-start sweep
- **PR #1461**: Reuse the split receiver's picosecond wait in the RX packet-start sweep
- **Issue #1413** (closed): Use the layout directory basename for LeafConfig.block
- **PR #1437**: refactor(analog): derive the check runner block from the leaf directory
- **Issue #1404** (closed): Share one build-and-parse helper across the seven USB stimulus scenarios
- **PR #1425**: Share one build-and-parse helper across the seven USB stimulus scenarios
- **Issue #1383** (closed): Exercise repeated-corner verdict reduction directly in grade_corners
- **PR #1396**: test: exercise repeated-corner verdict reduction directly in grade_corners
- **Issue #1430** (closed): Decode Markdown record-meta headers through parse_record_meta
- **PR #1445**: flow: decode record-meta headers through parse_record_meta
- **Issue #1317** (closed): Use the D+ pull-up trim settings in the PEX report
- **PR #1351**: Report the configured D+ pull-up trim count and load in PEX grading
- **Issue #1427** (closed): Reuse each UTMI post-layout path for its digest lookup
- **PR #1448**: Reuse each UTMI post-layout path for its digest lookup
- **Issue #1392** (closed): Build receiver edge-skew test measurements once per report
- **PR #1431**: Build receiver-skew test measurements once per report
- **Issue #1433** (closed): Pin UTMI post-layout JSON from the bytes the writer emits
- **PR #1451**: Pin UTMI post-layout JSON from the bytes written
- **Issue #1428** (closed): Share the single-ended receiver circuit body across threshold and Monte Carlo decks
- **PR #1449**: Share the single-ended receiver SPICE circuit body
- **Issue #1432** (closed): Use one list of excluded sample counts in mismatch grading and evidence lint
- **PR #1443**: Use one list of excluded sample counts in mismatch grading and evidence lint
- **Issue #1422** (closed): Derive receiver overlap formulas from the crossing directions
- **PR #1446**: Derive receiver overlap formulas from the crossing directions
- **Issue #1424** (closed): Check hold slack once when linting item 5 eligibility
- **PR #1438**: refactor: reuse the audited hold result for item 5 eligibility
- **Issue #1415** (closed): Use Python’s standard text wrapper for D+ pull-up deck comments
- **PR #1436**: refactor(sim): use textwrap for D+ pull-up load comments
- **Issue #1420** (closed): Feed synthetic library bytes directly into resistor-set tests
- **PR #1439**: test: feed synthetic library bytes directly into resistor-set tests
- **Issue #1411** (closed): Verify shared PEX grading through the existing runtime probe
- **PR #1416**: Verify all four PEX graders return the shared report
- **Issue #1421** (closed): Use the shared artifact manifest loader for analog evidence citations
- **PR #1435**: fix: report unreadable artifact manifests for each citation
- **PR #1429**: docs: Guide document maintenance update
- **Issue #1423** (closed): Require the ERC klt command in run_erc and drop its test-only release fallback
- **PR #1434**: Require the ERC klt command in run_erc and drop its test-only release fallback
- **Issue #1394** (closed): Keep one map of valid R_eff values in the trim evaluator
- **PR #1405**: sim: keep one map of valid R_eff values in the trim evaluator
- **Issue #1393** (closed): Read requested corner IDs directly in the PEX runner tests
- **Issue #1385** (closed): Reuse the selected GDS citation in the physical ERC check
- **Issue #1384** (closed): Use one klt synthesis fake for all ten synth_once test setups
- **Issue #1401** (closed): Use the shared digest implementation in the signoff checker
- **Issue #1363** (closed): Simplify RX framer shift registers by storing only seven history bits
- **Issue #1389** (closed): Publish the UTMI ERC report from the bytes checked in memory
- **Issue #1382** (closed): Check flow configuration reads in two lint passes
- **Issue #1386** (closed): Drop the unused campaign kind from the mismatch report fixture
- **Issue #1391** (closed): Check exclusive snapshot creation on one leaf
- **Issue #1380** (closed): Require the pin reader in the analog evidence lint and drop its unused fallbacks
- **Issue #1371** (closed): Move the test-only check_repo manifest wrapper into test_evidence_store.py
- **Issue #1372** (closed): Reuse sha256_bytes in mismatch fixture builders
- **Issue #1368** (closed): Consolidate four clean signoff rehash tests
- **PR #1373**: test(signoff): consolidate four clean rehash read-count tests
- **PR #1292**: docs: Guide document maintenance update
- **PR #1259**: docs: Guide document maintenance update
- **PR #1410**: Read requested corner IDs directly in PEX runner tests
- **PR #1402**: Reuse the selected GDS citation in the physical ERC check
- **PR #1419**: test: use one klt synthesis fake for the synth_once setups
- **PR #1417**: Reuse the shared SHA-256 helpers in the signoff checker
- **PR #1412**: Store only seven history bits in the RX framer shift registers
- **PR #1408**: fix(flow): publish the UTMI ERC report from the evaluated envelope
- **PR #1403**: Check flow configuration reads in two lint passes
- **PR #1406**: Drop the unused campaign kind from the mismatch report fixture
- **PR #1409**: Check the shared PEX snapshot collision on one receiver
- **PR #1407**: docs: Guide document maintenance update
- **PR #1399**: Require the pin reader in the analog evidence lint and drop its unused fallbacks
- **PR #1398**: Move the manifest repo check helper into its tests
- **PR #1397**: test: reuse sha256_bytes in mismatch fixture builders
- **PR #1343**: Use the production writer to restamp record fixtures
- **PR #1378**: refactor: simplify the phase-aligned RX EOP test helper
- **PR #1388**: test: replace four PEX status tests with one bench configuration assertion
- **PR #1387**: docs: Guide document maintenance update
- **PR #1347**: Reuse the committed analog record selected during test setup
- **PR #1364**: Share the cited post-layout suite comparison between flow lint and signoff
- **PR #1376**: test: remove three fake loaders from the substrate-isolation tests
- **PR #1374**: Build full-corner PEX test envelopes from the submitted request
- **PR #1377**: Archive the yield report used for mismatch grading
- **PR #1375**: Simplify the bit-sync testbench helpers
- **PR #1356**: Decode the UTMI clock-coverage inputs once per flow lint
- **PR #1346**: Drop mx_supply from the inverter spread check
- **PR #1355**: Read each cited analog LVS report once per signoff fixture
- **PR #1349**: flow: keep the UTMI ERC verdict in the layout-of-record publication path
- **PR #1357**: Refresh PEX DUT shims from exported SPICE netlists
- **PR #1345**: Reuse normalized corner sets in PVT request validation
- **PR #1354**: sim: remove three optional harness parameters no caller passes
- **PR #1361**: Delegate flow SHA-256 hashing to the shared integrity helpers
- **PR #1344**: Consolidate single-finding mismatch tests
- **PR #1358**: test: reuse record metadata helpers in flow and signoff fixtures
- **PR #1353**: test: lint the committed simulation evidence once in the read-count tests
- **PR #1348**: Stage Monte Carlo recovery reports from the bytes used to rank attempts
- **PR #1352**: test: share the measurement mutation fixture for PEX verdict comparisons
- **PR #1350**: Extract the batch job ID once per PASS record
- **PR #1329**: Index analog signoff store pins by exact member name
- **PR #1290**: Reuse the shared FV projection for UTMI synthesis records
- **PR #1204**: Drop the unused previous level from ReceiverSkew.offset
- **PR #1307**: Share the measured white-box name-failure rule across the post-layout evidence checks
- **PR #1294**: Define the DR-0017 build corner once
- **PR #1319**: Check the post-layout FV module against its cited testbench
- **PR #1323**: refactor(sim): share the PEX rule verdict across grading rows
- **PR #1316**: sim: reuse generated input bytes during Monte Carlo recovery
- **PR #1321**: Use one subprocess stub for PEX run IDs and refusals
- **PR #1326**: sim: derive staged artifact names in the shared uploader
- **PR #1322**: fix: stop the RX jitter edge recorder when stimulus fails
- **PR #1312**: Share evidence.json citation parsing between corner and mismatch linters
- **PR #1308**: test: drop unused metadata read in cross-corner physical record test
- **PR #1313**: Read the grader version once per signoff rehash pass
- **PR #1291**: Reuse the live manifest parse in both flow lint checks
- **PR #1311**: Use validated absolute rules in the PVT verdict cross-check
- **PR #1315**: Parse SKY130 revision pins once per flow lint invocation
- **PR #1288**: refactor: share the analog LVS power-connectivity check
- **PR #1293**: refactor: share as-built netlist selection across FV checks
- **PR #1286**: refactor: use the grader probe directly in the signoff skip marker
- **PR #1296**: Use the campaign JSON loader for Monte Carlo simulator reports
- **Issue #1314** (closed): Use the production writer to restamp record fixtures
- **Issue #1362** (closed): Remove the unused packet-start timestamp and wait overrides from the RX EOP test helper
- **Issue #1366** (closed): Replace four PEX status tests with one bench configuration assertion
- **Issue #1320** (closed): Reuse the committed analog record loaded by test setup
- **Issue #1338** (closed): Share the cited post-layout test suite comparison between flow lint and signoff
- **Issue #1369** (closed): Remove three fake loaders from the substrate-isolation tests
- **Issue #1370** (closed): Build full-corner PEX test envelopes from the full request
- **Issue #1365** (closed): Archive the yield report used for mismatch grading
- **Issue #1367** (closed): Drop the identity return and unused count override in the bit-sync tests
- **Issue #1340** (closed): Decode the UTMI clock-coverage inputs once per flow lint
- **Issue #1333** (closed): Drop mx_supply from the inverter spread check
- **Issue #1332** (closed): Read each cited analog LVS report once per signoff test fixture
- **Issue #1334** (closed): Keep the UTMI ERC verdict in the layout-of-record publication path
- **Issue #1327** (closed): Generate PEX DUT shim bodies from exported circuit netlists
- **Issue #1328** (closed): Reuse normalized corner sets in PVT request validation
- **Issue #1324** (closed): Remove three optional parameters no caller passes in the sim harness (build_request netlist, spec_limits.apply rows, mismatch._fmt nd)
- **Issue #1336** (closed): Delegate flow SHA-256 hashing to the shared integrity helpers
- **Issue #1318** (closed): Merge the two identical-bodied single-finding tests in sim/tests/test_mismatch.py and drop its unused re import
- **Issue #1335** (closed): Reuse record metadata helpers in flow and signoff fixtures
- **Issue #1325** (closed): Run the committed simulation evidence lint once in its read-count tests
- **Issue #1331** (closed): Stage Monte Carlo recovery reports from the bytes used to rank attempts
- **Issue #1337** (closed): Share the measurement mutation fixture for PEX verdict comparisons
- **Issue #1339** (closed): Reuse the batch job ID in check_pass_record’s manifest comparison
- **Issue #1342** (closed): Reuse line_bit_phase in the TX framer drive-enable decode
- **Issue #1302** (closed): Index store members once per analog signoff manifest
- **Issue #1279** (closed): Reuse the shared FV count projection in synthesis records
- **Issue #1188** (closed): Drop the unused previous level from ReceiverSkew.offset
- **Issue #1267** (closed): Share the measured white-box name-failure rule across the post-layout evidence checks
- **Issue #1271** (closed): Define the DR-0017 build corner once
- **Issue #1310** (closed): Check the post-layout FV module against its cited source file
- **Issue #1305** (closed): Compute the PEX rule verdict once for scaled and raw display rows
- **Issue #1306** (closed): Reuse generated input bytes during Monte Carlo recovery
- **Issue #1303** (closed): Use one subprocess stub for PEX run IDs and refusals
- **Issue #1309** (closed): Derive staged artifact names in the shared simulation uploader
- **Issue #1304** (closed): Reuse Monitor for the jitter bench’s pin-edge recorder
- **Issue #1299** (closed): Share evidence.json Links citation parsing between corner and mismatch lint
- **Issue #1298** (closed): Remove the redundant metadata read in the cross-corner physical record test
- **Issue #1301** (closed): Read the grader version once for signoff repair hints
- **Issue #1265** (closed): Reuse the live manifest parse in both flow lint checks
- **Issue #1295** (closed): Use validated absolute rules in the PVT verdict cross-check
- **Issue #1300** (closed): Stop decoding SKY130 revision pins for every analog layout record
- **Issue #1270** (closed): Share the power-connectivity validation for native and curated analog LVS
- **Issue #1269** (closed): Identify the as-built netlist with one FV source-row lookup
- **Issue #1276** (closed): Remove the test-only grader_identity_problem wrapper from the signoff gate
- **Issue #1280** (closed): Use one JSON loader for committed Monte Carlo campaign members
- **Issue #1085** (closed): Share one PEX manifest read across record and campaign citations
- **Issue #1093** (closed): Publish the netlist bytes compared by UTMI synthesis
- **Issue #1090** (closed): Verify UTMI post-layout work copies against the preflight layout digests
- **Issue #1095** (closed): Use the flow SHA-256 helpers in the analog leaf record writer
- **Issue #1092** (closed): Remove two unused bench paths from the PEX equivalence tests
- **Issue #1084** (closed): Share Git metadata capture across simulation runners and remove mismatch._git
- **PR #1289**: Reuse STA slack and violation fields across evidence writers and lint
- **PR #1297**: Scan shared UTMI records once per signoff fixture
- **PR #1285**: refactor: resolve compared envelope filenames in one artifact traversal
- **PR #1287**: Remove duplicate receiver ERC and LVS mutation cases
- **PR #1284**: Share flow document parametrization across record tests
- **PR #1281**: fix: count the artifact manifest paths checked by lint
- **PR #1282**: List simulation experiments once in the analog evidence lint
- **Issue #1277** (closed): Reuse STA slack and violation fields across evidence writers and lint
- **Issue #1283** (closed): Scan the signoff fixture record directory once for both UTMI corners
- **Issue #1275** (closed): Resolve compared envelope filenames in one artifact traversal
- **Issue #1273** (closed): Remove repeated receiver ERC and LVS mutation cases
- **Issue #1274** (closed): Share the flow document parametrization across five record lint tests
- **Issue #1278** (closed): Count artifact manifests from the paths checked by lint
- **Issue #1264** (closed): List simulation experiments once in the analog evidence lint
- **Issue #1238** (closed): Share the RX sampling loop across both error-reporting modes
- **Issue #1218** (closed): Define flow record header delimiters and JSON decoding once
- **Issue #1214** (closed): Index selected campaign stems once for Monte Carlo recovery
- **Issue #1152** (closed): Stop parsing UTMI record history after signoff finds all three producers
- **Issue #1232** (closed): Reuse the shared cocotb Monitor for the bit-sync sampler
- **Issue #1249** (closed): Reuse limited_request in the skew, pull-up and receiver spec-limit tests
- **Issue #1223** (closed): Share the stored evidence table check across corner records, Monte Carlo records and campaign summaries
- **Issue #1250** (closed): Share the synthetic D+ pull-up ladder and pad-voltage helpers across simulation tests
- **Issue #1252** (closed): Skip evidence metadata subprocesses for PVT debug probes
- **Issue #1229** (closed): Centralize seven repeated SHA-256 pin expressions in the signoff checker
- **Issue #1235** (closed): Share raw PEX check rows between the single-ended receivers and D+ pull-up
- **Issue #1230** (closed): Capture each experiment’s live mc.json once during lint
- **Issue #1225** (closed): Reuse the campaign naming rule in stored mismatch coverage lint
- **Issue #1234** (closed): Scan each receiver waveform once per edge-skew transition
- **PR #1253**: refactor(verification): share the RX sampling loop across both error-reporting modes
- **PR #1251**: refactor: define flow record header delimiters and JSON decoding once
- **PR #1272**: Index selected campaign stems once for Monte Carlo recovery
- **PR #1261**: perf: stop scanning UTMI records once all producers are found
- **PR #1257**: Reuse the shared cocotb Monitor for the bit-sync sampler
- **PR #1262**: test: reuse limited_request in skew, pull-up and receiver spec-limit tests
- **PR #1260**: Share the stored evidence table check across records and campaign summaries
- **PR #1268**: Share the synthetic D+ pull-up ladder and pad-voltage helpers across simulation tests
- **PR #1266**: Skip evidence metadata lookups for PVT debug probes
- **PR #1256**: Centralize the signoff SHA-256 pin format in sha256_bytes
- **PR #1255**: Share raw PEX check rows between the SE receivers and D+ pull-up
- **PR #1254**: Capture each experiment's live mc.json once during lint
- **PR #1247**: Reuse the campaign naming rule in stored mismatch coverage lint
- **PR #1248**: Scan each receiver waveform once per edge-skew transition
- **PR #1246**: Share the SKY130 deck pin across the three analog ERC checks
- **PR #1241**: refactor(flow): read the UTMI DRC deck hash from the loaded coverage document
- **PR #1244**: Share UTMI physical ERC connectivity fields between minting and lint
- **PR #1245**: Inline the physical flow's private _save wrapper into five request writes
- **PR #1240**: Read the corner matrix once when minting a UTMI post-layout record
- **PR #1243**: Derive the cited UTMI request from the full-suite run
- **PR #1242**: Reuse the shared snapshot composer for Monte Carlo decks
- **PR #1239**: Require selected Monte Carlo coverage at the grading boundary
- **PR #1143**: refactor: reuse bits_of_int for USB token fields
- **PR #1220**: refactor: reuse staged mismatch report names for grading and upload
- **PR #1231**: refactor: share the PVT report corner index across consumers
- **PR #1208**: Use layout roles for staged UTMI inputs
- **PR #1221**: Select artifact duplicate candidates by run ID from one Git path index
- **PR #1211**: test: build the D+ PEX mutation cases from one fresh pytest fixture
- **PR #1224**: refactor: share the simulation manifest filename formatter
- **PR #1222**: refactor: select PVT grading points from the submitted request
- **PR #1202**: refactor: build the D+ trim voltage names once
- **PR #1219**: Share ERC rule-row selection with the analog leaf gate
- **PR #1203**: refactor: reuse resolve_sta for postlayout SDF requests
- **PR #1199**: refactor: use the display bounds directly in the PVT spec-limit table
- **PR #1212**: refactor: read the pull-up PEX trim summary from its own check row
- **PR #1210**: Reuse the verified grader pin in the signoff success message
- **PR #1205**: refactor: remove the two-value artifact manifest loader
- **PR #1207**: Pass the DRC requirement directly to each UTMI corner
- **PR #1201**: Pass the checked cell-library paths to both post-layout FV requests
- **PR #1200**: Read each PEX grading corner’s supply once
- **PR #1206**: refactor: define the five common STA lint fields once
- **PR #1189**: Use the shared digest helper for empty evidence files
- **PR #1196**: layout/analog: skip the discarded predecessor lookup in the --record preflight
- **PR #1190**: Remove the test-only sim load_json path reader
- **PR #1191**: Route manifest and library pin checks to harness.integrity.sha256_file
- **Issue #1226** (closed): Share the SKY130 deck pin across the three analog ERC checks
- **Issue #1216** (closed): Read the UTMI DRC deck hash directly from the loaded coverage document
- **Issue #1236** (closed): Share UTMI physical ERC connectivity fields between minting and lint
- **Issue #1217** (closed): Inline the physical flow’s private _save wrapper into five request writes
- **Issue #1237** (closed): Read the corner matrix once when minting a UTMI post-layout record
- **Issue #1233** (closed): Derive the cited UTMI verification request from the full-suite request
- **Issue #1227** (closed): Reuse the shared deck/include composer for Monte Carlo assembly
- **Issue #1228** (closed): Require selected Monte Carlo coverage at the grading boundary
- **Issue #1131** (closed): Reuse bits_of_int for USB token fields in raw_field_bits
- **Issue #1198** (closed): Use staged mismatch report names for yield input and upload
- **Issue #1141** (closed): Index PVT report corners once for grading and log collection
- **Issue #1193** (closed): Use layout roles for staged UTMI inputs
- **Issue #1174** (closed): Select artifact duplicate candidates by run ID from one Git path index
- **Issue #1194** (closed): Build the D+ PEX mutation cases from one fresh pytest fixture
- **Issue #1213** (closed): Use one filename for published simulation manifests and their citations
- **Issue #1215** (closed): Reuse submitted PVT axes to select the points to grade
- **Issue #1182** (closed): Reuse the validated D+ trim voltage names
- **Issue #1175** (closed): Reuse analog ERC rule-row selection in the live leaf gate
- **Issue #1178** (closed): Reuse resolve_sta for postlayout SDF requests
- **Issue #1195** (closed): Use the display bounds directly in the PVT spec-limit table
- **Issue #1177** (closed): Read the pull-up PEX trim summary from its own check row
- **Issue #1192** (closed): Reuse the verified grader pin in the signoff success message
- **Issue #1180** (closed): Remove the redundant two-value artifact manifest loader
- **Issue #1185** (closed): Pass the DRC requirement directly through the UTMI physical driver
- **Issue #1187** (closed): Pass the checked cell-library paths to both post-layout FV requests
- **Issue #1183** (closed): Read each PEX unit’s supply once when building extracted grading inputs
- **Issue #1181** (closed): Define the five common STA lint fields once
- **Issue #1168** (closed): Use the imported sha256_bytes for empty files in the sim artifact store
- **Issue #1158** (closed): Select the default analog layout predecessor only when minting the record
- **Issue #1167** (closed): Remove the test-only sim load_json path reader and exercise malformed yield names through the mismatch lint
- **Issue #1173** (closed): Route manifest and library pin checks straight to harness.integrity.sha256_file
- **Issue #1160** (closed): Remove the test-only open_pdks pin wrapper from run_flow
- **PR #1184**: refactor: remove the redundant flow PDK pin reader
- **Issue #1142** (closed): Reuse sha256_bytes in the flow lint file cache
- **PR #1179**: Reuse sha256_bytes in the flow lint file cache
- **Issue #1153** (closed): Default the receiver grading summary in the shared PEX runner
- **PR #1169**: refactor(sim): default the receiver grading summary in the shared PEX runner
- **Issue #1156** (closed): Render min/max tables from grouped measurements
- **PR #1172**: Render min/max tables from grouped measurements
- **Issue #1161** (closed): Pin the UTMI verification templates and matrix from their first read
- **PR #1176**: Pin the UTMI verification templates and matrix from their first read
- **Issue #1155** (closed): Share the schematic testbench lookup across PEX graders
- **PR #1170**: refactor: load schematic grading testbenches through Bench
- **Issue #1136** (closed): Remove the redundant PID slice in the USB FS packet decoder
- **PR #1145**: perf: avoid a redundant PID slice in the USB FS parser
- **Issue #1157** (closed): Reuse the harness text decoder for artifact manifests
- **PR #1171**: Reuse the harness text decoder for artifact manifests
- **Issue #1162** (closed): Use the shared JSON serializer for UTMI physical stage reports
- **PR #1166**: Use the shared JSON serializer for UTMI physical reports
- **Issue #1148** (closed): Remove unused imports in the simulation evidence lint and two sim tests
- **PR #1165**: Remove unused imports in the evidence lint and two sim tests
- **Issue #1144** (closed): Define the three section metadata fields once in matrix.py
- **PR #1163**: Define the three section metadata fields once in matrix.py
- **Issue #1130** (closed): Remove the retired RX FIFO diagnosis from new synthesis records
- **PR #1159**: Remove the retired RX FIFO diagnosis from new synthesis records
- **Issue #1138** (closed): Require resolved requests in the UTMI physical gate and preview
- **PR #1151**: Require resolved requests in the UTMI physical gate and preview
- **Issue #1132** (closed): Share the SDF dropped-class count projection between the UTMI writer and lint
- **PR #1150**: refactor(flow): share the SDF dropped-class count projection between the UTMI writer and lint
- **PR #1134**: docs: Guide document maintenance update
- **Issue #1135** (closed): Remove redundant request path and digest fields after the flow lint FileReads consolidation
- **PR #1149**: refactor(flow): drop RequestDocument's unused path and digest
- **Issue #1139** (closed): Remove the repeated open_pdks revision comparisons after simulation preflight
- **PR #1147**: refactor(sim): rely on preflight for the open_pdks revision check
- **Issue #1140** (closed): Reuse verified deck and report digests in the Monte Carlo evidence lint
- **PR #1146**: refactor(sim): reuse verified deck and report digests in the Monte Carlo lint
- **Issue #1098** (closed): Reuse the parsed predecessor in UTMI evidence writers
- **PR #1107**: refactor(flow): reuse the parsed predecessor in UTMI evidence writers
- **Issue #1114** (closed): Reuse signoff's digest memo for repeated inventory members
- **PR #1128**: perf: hash each signoff inventory member path once per run
- **Issue #1122** (closed): Remove the testbench matrix-ID wrapper and resolve each variant once
- **PR #1137**: refactor: reuse the resolved testbench matrix ID
- **Issue #1129** (closed): Inline the sole abs_from_flow call in resolve_synth
- **PR #1133**: Inline the sole abs_from_flow call in resolve_synth
- **Issue #1108** (closed): Use the PEX test envelope to select mismatch rows and remove 14 bench request rereads
- **PR #1127**: Select PEX mismatch rows from the test envelope and remove bench request rereads
- **Issue #1109** (closed): Share the UTMI hold-slack rule between the physical runner and record lint
- **PR #1125**: refactor(flow): share the UTMI hold-slack rule between runner and lint
- **Issue #1113** (closed): Format each PEX corner ID once before pairing it with measurements
- **PR #1126**: Format each PEX corner ID once before pairing it with measurements
- **PR #1123**: docs: Guide document maintenance update
- **Issue #1115** (closed): Use one Git HEAD lookup when minting an analog layout record
- **PR #1120**: Use one Git HEAD lookup when minting an analog layout record
- **Issue #1102** (closed): List UTMI RTL once per physical record and share the source selector with post-layout
- **PR #1110**: flow: list UTMI RTL once per physical record and share the source selector
- **Issue #1119** (closed): Reuse the captured Git revision for UTMI synthesis and physical record IDs
- **PR #1124**: Reuse the captured Git revision for UTMI synthesis and physical record IDs
- **Issue #1103** (closed): Read each Monte Carlo recovery envelope once for selection and provenance
- **PR #1118**: Read each Monte Carlo recovery envelope once
- **Issue #1100** (closed): Share the first-byte FF golden wire decoder across RX and TX tests
- **PR #1116**: test: share the first-byte FF golden wire decoder across RX and TX benches
- **Issue #1105** (closed): Remove the flow lint's circular dependency on the post-layout driver
- **PR #1117**: refactor(flow): decouple record lint from the post-layout driver
- **Issue #1096** (closed): Skip 56 ineligible UTMI record reads in digital signoff
- **PR #1101**: Skip ineligible UTMI record reads in digital signoff
- **PR #1112**: Publish the netlist bytes compared by UTMI synthesis
- **PR #1104**: Use the flow SHA-256 helpers in the analog leaf record writer
- **PR #1099**: Remove unused PEX bench paths from equivalence tests
- **PR #1097**: Verify UTMI post-layout work copies against the preflight layout digests
- **PR #1091**: refactor(sim): share Git metadata capture across runners, remove mismatch._git
- **PR #1089**: sim(pex): add full-corner receiver pex requests and a --full runner option
- **PR #1088**: refactor(sim): share one manifest read across record and campaign citations
- **PR #1087**: docs: Guide document maintenance update

### 2026-12-29
- **PR #1079**: chore(loom): resync installed Loom to v0.20.203
- **PR #1082**: refactor(sim): share the stale-file check across the testbench generators
- **Issue #1081** (closed): Share the stale-file check and rewrite loop across the three sim testbench generators
- **PR #1076**: evidence(diff-driver-pex): klt 0.10.12 keeps 13 legacy-star nets; mark superseded receiver pex reports

- **PR #1074**: chore(loom): resync installed Loom to v0.20.200

### 2026-12-28

- **PR #1073**: chore(loom): resync installed Loom to v0.20.199
- **Issue #1069** (closed): usb_utmi_top: false TxReady when TxValid rises as a packet ends, so the next packet loses its first byte
- **PR #1072**: fix(rtl): no TxReady for a byte the framer did not take when TxValid rises as a packet ends
- **PR #1070**: chore(loom): resync installed Loom to v0.20.196
- **Issue #1067** (closed): Build PEX grading reports once for the single-ended receivers and D+ pull-up
- **PR #1068**: refactor(sim): share the PEX graders' report assembly
- **PR #879**: docs: record driver yield feasibility study as decision record 0019
- **Issue #860** (closed): T1 item 6 (analog): driver matching and crossover miss the yield target; study schematic-level levers and record feasibility in a decision record

### 2026-12-27

- **PR #1065**: refactor(sim): pass one run directory to invoke_klt so the request and netlist cannot diverge
- **Issue #1064** (closed): Pass one run directory to invoke_klt in the analog corner harness
- **PR #1063**: chore(loom): resync installed Loom to v0.20.192

### 2026-12-26

- **Issue #1053** (closed): Share the analog ERC record projection between the leaf runner and flow lint
- **PR #1058**: refactor(flow): share the analog ERC record projection between the leaf runner and flow lint
- **Issue #1060** (closed): Check the UTMI physical request bundle directly and drop four template wrappers
- **PR #1061**: refactor(flow): resolve the UTMI physical requests straight from the shared resolvers
- **Issue #1045** (closed): Publish UTMI physical reports from the envelopes checked in the same run
- **PR #1054**: fix(flow): publish UTMI physical reports from the envelopes checked in the same run
- **Issue #1057** (closed): Drop the temporary JSON request files from UTMI synthesis verification
- **PR #1059**: refactor(flow): submit the UTMI synthesis verification requests inline
- **Issue #1055** (closed): Drop the ignored evaluate_timing argument and the stub-specific unconstrained note: the real top is now the only caller
- **PR #1056**: refactor(flow): drop evaluate_timing's ignored argument and the stub-specific unconstrained note
- **Issue #954** (closed): Stop committing the passing gates' antenna rows in the real top's ERC report: it is the largest tracked file, and every layout change rewrites it
- **PR #1046**: perf(flow): leave the passing gates' antenna rows out of the real top's ERC report
- **Issue #1049** (closed): Resolve the UTMI synthesis request once for both reproducibility runs and their record
- **PR #1052**: refactor(flow): resolve the UTMI synthesis request once for both runs and their record
- **Issue #1050** (closed): Share the negative-control deck transformation between the Monte Carlo runner and evidence lint
- **PR #1051**: refactor(sim): share the control-deck transformation between the Monte Carlo runner and its lint
- **Issue #1043** (closed): Freeze analog layout reports directly from the stdout that passed checks
- **PR #1047**: fix(analog): freeze leaf reports from the stdout that passed checks
- **Issue #1039** (closed): Trim the analog lint fixtures to standing records and their predecessors
- **PR #1040**: test(flow): trim the analog lint fixtures to standing records and their predecessors
- **Issue #1041** (closed): Load only the selected matrix for corner simulations
- **PR #1044**: refactor(sim): load only the selected matrix for corner simulations
- **Issue #1013** (closed): Retire the stub's record-minting path from flow/run_flow.py: 853 of its 1463 lines only produce utmi_stub smoke records, which anchor no design claim
- **Issue #1022** (closed): Remove the committed layout/utmi_stub.* copies: nothing reads them, and the record lint passes without them
- **PR #1038**: refactor(flow): retire the stub's record-minting path and freeze its records (#1013, #1022)
- **Issue #1024** (closed): Remove --records-from-build from the UTMI physical driver: a second publication path that only tests call in-tree
- **PR #1036**: refactor(flow): remove --records-from-build from the UTMI physical driver
- **Issue #1029** (closed): Require the validated native LVS request in analog leaf helpers
- **PR #1035**: Require the validated native LVS request in the analog leaf helpers
- **PR #1034**: chore(loom): resync installed Loom to v0.20.187
- **Issue #1010** (closed): Remove the retired strobe-qualified EOP detector from the receive RTL: only its own negative control builds it
- **Issue #1020** (closed): Receive path: after an aborted packet the SYNC search re-locks on its remaining bits, raising a spurious second RxActive
- **PR #1033**: Hold the SYNC search after an aborted packet until its EOP or a long idle
- **PR #1032**: chore(loom): resync installed Loom to v0.20.186
- **Issue #1028** (closed): Share the temporary flow workspace fixture between DRC and synthesis netlist tests
- **PR #1030**: Share one flow workspace fixture between the DRC deck and synth netlist tests
- **Issue #947** (closed): Replace the flow lint's six snapshot classes with one per-run file cache: about 540 fewer lines, and 34 files are still opened more than once per run
- **PR #1027**: Replace the flow lint's six snapshot classes with one per-run file read

### 2026-12-25

- **Issue #1001** (closed): Remove the DP/DM wire-loopback suite: it compiles no RTL, and the real RTL suites already drive the transceiver model it was built to prove
- **PR #1023**: refactor(verification): remove the DP/DM wire-loopback suite and the BFM's monitor side
- **Issue #965** (closed): Retire the ERC command examples that skip substrate isolation when the five analog leaf records are refreshed
- **PR #1025**: Retire the analog leaf ERC command examples and re-mint the five leaf records
- **Issue #970** (closed): Remove attribution_walk.py from diff-driver-pex: it reproduces a klt resistance figure that klt stopped reporting in November, and nothing runs it
- **PR #1026**: chore(sim): remove attribution_walk.py from diff-driver-pex
- **Issue #955** (closed): Remove the ungraded baseline LVS run from the analog leaf checks: it has read `mismatch` in all 51 records and is the largest report each one freezes
- **PR #1014**: refactor: stop running the ungraded baseline LVS in analog leaf checks
- **Issue #906** (closed): Remove the timing waiver path from flow/: its table has never held an entry, and the real top refuses one
- **PR #1019**: Remove the unused timing waiver path from flow/
- **Issue #933** (closed): Remove the re-pin history from signoff/toolchain.json's note: four of nine edits changed no pin field, and it still reads item 11 analog as unmet
- **PR #1021**: docs(signoff): drop the re-pin history from signoff/toolchain.json's note
- **PR #1017**: chore(loom): resync installed Loom to v0.20.184
- **Issue #910** (closed): Remove the flow lint's opt-in --klt-check tier: it fails on all 386 committed reports and nothing runs it
- **PR #1007**: refactor(flow): remove the lint's opt-in --klt-check tier
- **Issue #945** (closed): Remove the stub's copied results from docs/characterization.md: all six records it calls current were superseded on 2026-10-22, and section 5 says no record measures the real RTL
- **PR #1018**: docs(characterization): remove the stub's copied results and point to the records
- **Issue #911** (closed): Remove the second copy of the grader pin from signoff/check.py: read signoff/toolchain.json, as the CI job already does
- **PR #1012**: refactor(signoff): read the grader pin from signoff/toolchain.json alone
- **Issue #1004** (closed): Receive path: test the missing-EOP watchdog, which no testbench drives
- **PR #1006**: test: drive the receive path's missing-EOP watchdog
- **Issue #948** (closed): Remove the stub's post-layout driver from flow/: the real top has its own, no check reads the stub's result, and its next record would deny the real top's layout exists
- **PR #1016**: refactor(flow): retire the stub's post-layout driver
- **Issue #964** (closed): Stop binding the physical driver's source in the item 2 layout attestation: 11 of 18 re-attestations moved nothing else, and the layout never changed in those
- **PR #1008**: fix(signoff): stop binding the physical driver's source in the item 2 layout attestation
- **Issue #1005** (closed): Receive path: measure data-edge jitter tolerance in RTL against the USB 2.0 receiver limits
- **PR #1009**: test: measure receive-path data-edge jitter tolerance against the USB 2.0 receiver limits
- **Issue #998** (closed): Stop running extract, LVS and DRC on the five UTMI top rebuilds that are never committed: not verdicts of record, and they have matched in all ten six-corner runs

### 2026-12-24

- **Issue #999** (closed): Receiver misses an end-of-packet of 130 ns or less; USB 2.0 requires 82 ns
- **PR #1003**: fix(rtl): qualify EOP by the duration of its SE0
- **Issue #1000** (closed): Receiver drops a whole packet at some clock phases: first SYNC bit sampled twice
- **PR #1002**: fix: sample the first SYNC bit once at every start phase
- **PR #997**: chore(loom): resync installed Loom to v0.20.176
- **Issue #900** (closed): T1 item 5 (analog), row 6-17: no record states the single-ended receivers' output interface as its claim
- **PR #996**: feat: ratify row 6-17's skew window and cite the edge-skew record
- **Issue #867** (closed): Remove the post-layout driver's own source from the inputs its records pin
- **Issue #902** (closed): The committed usb_utmi_top layout does not close at the slow corners: the six passing records time six different builds
- **PR #995**: feat(flow): make the closing build the usb_utmi_top layout of record and time every corner on it

### 2026-12-23

- **PR #895**: Bump Repo Skills 0.29.20 -> 0.29.29
- **Issue #990** (closed): docs: stray path token in signoff/README.md item-8 row, and an unqualified VOH-fixture claim in characterization.md
- **PR #994**: docs: scope the VOH vsup-ceiling claim to pull-down fixtures
- **Issue #992** (closed): The item 2 attestation description names a superseded producing record, and the README now points readers at it
- **PR #993**: docs: name no flow record id in the item 2 attestation
- **Issue #921** (closed): Remove the per-run ids and figures copied into signoff/README.md's digital rows: 13 of 14 re-mints edited them by hand, and the item 9 row still counts 9 analog testbenches of 17
- **PR #991**: docs: remove per-run ids and figures from signoff status-table rows
- **Issue #987** (closed): characterization: static-driver VOH at the 24.80 kΩ host load is neither measured nor listed as unmeasured
- **PR #989**: docs: list static driver VOH at 15.75 and 24.80 kΩ as unmeasured
- **Issue #905** (closed): Carry the DR-0003 Decision 2 and 3 ratification into docs/porting-plan.md, docs/ROADMAP.md and the two analog inventories
- **PR #988**: docs: update port plan and roadmap for ratified DR-0003 decisions
- **Issue #865** (closed): T1 item 5 (analog), rows 6-12, 6-13 and 6-15: rule on DR-0003 Decisions 2 and 3, then apply the record's consequences
- **PR #901**: docs: record DR-0003 Decisions 2 and 3 as ratified and apply them
- **Issue #985** (closed): Replace the guard workaround in docs/environment-setup.md's scratch section: worktree sessions were never denied, and its third rule is wrong
- **PR #986**: docs: clarify scratch paths for issue worktrees and the main checkout
- **Issue #981** (closed): Let klt compare the analog netlists in design/check_netlist.py: the script's own comparison called all five stale after a klt update, while klt's check matched them
- **PR #983**: refactor: use klt to check analog netlist freshness
- **Issue #978** (closed): Lint once, not 17 times, to test that each flow request template is read once: that one test adds about 15 s to every npm run lint
- **PR #982**: test(flow): check every request template from a single lint
- **Issue #977** (closed): Copy each selected Monte Carlo output directory once during batch recovery
- **PR #979**: perf: copy each selected Monte Carlo output directory once
- **Issue #973** (closed): Remove the September cocotb recipe from docs/environment-setup.md: klt dropped the wrong Python 3.13 hint in 0.7.0, and one uvx command now does the job
- **PR #976**: docs: replace the September cocotb recipe with one uvx command
- **Issue #974** (closed): spec/architecture.md still sends readers to the porting plan for open device choices, which PR #971 removed
- **PR #975**: docs: point the architecture spec to sky130 device choices
- **Issue #968** (closed): Assemble the driver’s nominal Monte Carlo deck once so its controls use the same circuit
- **PR #972**: fix: assemble each nominal Monte Carlo deck once per run
- **Issue #967** (closed): Remove the finished planning steps and copied results from docs/porting-plan.md: it says no analog circuit exists, and that no resistor spread was run where two sweeps fail
- **PR #971**: docs: drop finished steps and copied results from the porting plan
- **Issue #969** (closed): Post-layout verify: klt sta's SDF resolves through envelope_path and would break the same way as #957 if that stage reports scope: external
- **Issue #957** (closed): Stub flow: run_flow.py fails after synthesis on the installed klt, which reports netlist_path as external under flow/build/
- **PR #966**: fix(flow): locate a redacted synthesis netlist from the klt run_id
- **Issue #962** (closed): README.md still sends readers to design/README.md for 'per-block results', which #956 removed from that file
- **PR #963**: docs: point readers to the analog bench records
- **Issue #940** (closed): Remove the per-cluster dead-metal rows from the real top's extraction reports: no code reads them, and they are a third of the tracked tree
- **PR #960**: chore: leave the dead-metal rows out of the real top's extraction reports
- **Issue #959** (closed): Stop writing a fixed list of upstream issues into every flow record: all 15 are closed, and a note beside it denies TNS figures the same record prints
- **PR #961**: fix: stop copying historical tool gaps into new flow records
- **Issue #952** (closed): Remove the per-run results copied into design/README.md: it calls the driver's passive spread unsimulated, but two recorded 225-point sweeps vary it and both fail
- **PR #956**: docs: drop copied run results from the analog design notes
- **Issue #953** (closed): Stub flow: run_flow.py runs DRC on the installed klt by default, so the documented commands write records the lint refuses
- **PR #958**: fix(flow): run the stub's DRC on the pinned klt release by default
- **Issue #949** (closed): Stop re-linting superseded real-top records in the flow lint tests: 16 of 73 are enough, and the suite gets slower with every re-mint
- **PR #950**: test(flow): lint only current real-top records in the lint's tests
- **Issue #929** (closed): Remove the flow's own `klt extract` argument translators: klt reads a request document for that stage, and the three files say to replace them when it does
- **PR #951**: refactor: hand klt extract a request document instead of flags
- **Issue #942** (closed): Drop the "which is why `Y` appears there" clause from POWER_CONNECTIVITY_NOTE: 51 records minted since 2026-10-22 have no `Y` in `power_pins`
- **PR #946**: fix(flow): stop power note asserting a `Y` entry in power_pins
- **Issue #943** (closed): Remove the yowasp-yosys workaround from docs/environment-setup.md: klayout-tools#560 closed on 2026-08-05, and the committed netlist comes from a native build
- **PR #944**: docs: align Yosys setup with the committed UTMI netlist
- **Issue #939** (closed): Remove the supply-to-signal pairing the stub flow asserts in its record renderer, its test and flow/README.md: the eight records that state it have LVS reports without one
- **PR #941**: fix(flow): stop stub records asserting an unmeasured LVS pairing

### 2026-12-22

- **Issue #936** (closed): Clarify which simulation record formats use PASS and FAIL in the README field list
- **PR #938**: docs(sim): say where a record's Status is PASS or FAIL and where it is not
- **Issue #932** (closed): Read the physical timing record’s constraints from its archived STA request
- **PR #934**: fix(flow): quote a physical record's STA constraints from its archived request
- **Issue #935** (closed): Remove the record ids and counts copied into layout/analog/README.md's curated LVS section: the #438 defect is back, and its lineage note now reads backwards
- **PR #937**: docs: name cited curated LVS reports by rule in the analog README
- **Issue #926** (closed): Remove the per-run results copied into sim/README.md: 25 of 37 record commits edited them by hand, and it still reports the D+ pull-up post-layout bench as failing
- **PR #930**: docs(sim): point bench sections to the standing records
- **Issue #928** (closed): Remove the klt pdk find fallback from flow/run_flow.py: klayout-tools#1868 closed on 2026-09-16, and no test runs the branch
- **PR #931**: chore: remove the klt pdk find fallback from PDK root resolution
- **Issue #925** (closed): Remove the fleet version-skew opt-out from the analog cold-start commands: the skew ended on 2026-10-16, and 11 inventory entries and 8 README commands still pass it
- **PR #927**: docs(sim): drop the runner version-check opt-out from corner commands
- **Issue #923** (closed): Remove the update log from section 4 of docs/characterization.md: eight re-mints edited it by hand, each moved the item 8 pin, and three passages contradict the tree
- **PR #924**: docs: name UTMI top records by rule in the characterization report
- **Issue #916** (closed): Measure the full-speed driver and D+ pull-up at the external load endpoints
- **PR #922**: feat(sim): measure the FS driver and D+ pull-up at load endpoints
- **Issue #912** (closed): Remove the hand-copied PDK revision from the item 9 testbench inventory: it names the pin retired on 2026-10-15, and no check reads it
- **PR #915**: fix: point the item 9 inventory at the hashed PDK pin file
- **Issue #918** (closed): Remove the per-build counts copied into the post-layout driver's tests: three of four re-mints edited them by hand, and the standing record states them
- **PR #919**: test(flow): read post-layout test counts from the standing record
- **Issue #914** (closed): Reuse the six physical-flow requests that pass preflight for each UTMI corner
- **PR #920**: fix(flow): hand each UTMI stage the request the static gate checked
- **Issue #913** (closed): Spec section 6 has no pad capacitance or single-ended receiver hysteresis row for the full-speed commitment
- **PR #917**: docs: propose full-speed capacitance and hysteresis dispositions
- **Issue #907** (closed): Assess full-speed driver and D+ pull-up coverage at USB load endpoints
- **PR #909**: docs: assess full-speed driver and pull-up load endpoints
- **Issue #903** (closed): Remove the per-run figures copied into layout/README.md: five disagree with the standing records and every re-mint edits them by hand
- **PR #908**: docs: point UTMI layout measurements to the standing records
- **Issue #557** (closed): Real UTMI top: close the ss_n40C_1v60 hold violation (and give clk_utmi a P&R clock tree)
- **PR #904**: fix: declare clk_utmi to P&R and close the ss_n40C_1v60 hold verdict
- **Issue #872** (closed): Remove the stub's ERC supply spec and report: nothing reads them and the report no longer matches the committed GDS
- **PR #899**: chore: remove the utmi_stub ERC supply spec and report
- **Issue #898** (closed): Correct the installed guide’s description of write holds with pacing off
- **PR #897**: chore(loom): resync installed Loom to v0.20.165
- **Issue #894** (closed): DR-0011's I/O timing budget is one pad-side input short: add `rxd` to Decision 5, its false_path list, the port table and the capture-pin count
- **PR #896**: docs: add rxd to DR-0011's asynchronous pad-side input exception
- **Issue #866** (closed): UTMI top: add an input for the differential receiver's RXD and recover data from it; reception would otherwise run through the single-ended receivers
- **PR #893**: feat: recover FS data from the differential receiver's rxd input
- **Issue #890** (closed): sim harness: a backend-failure record can carry an empty failure reason
- **PR #891**: fix: name the backend failure reason in sim harness FAIL records
- **PR #892**: chore(loom): resync installed Loom to v0.20.164
- **Issue #864** (closed): T1 item 5 (analog), row 6-16: state the pull-up enable/disable as a bench claim, as row 6-08 is, and cite it
- **PR #874**: feat(signoff): cite the pull-up enable/disable states for row 6-16
- **Issue #882** (closed): spec/architecture.md PLL row still reports LVS open on closed sky130-pll#18
- **PR #886**: docs(spec): correct the partition table's PLL LVS status as decision record 0013
- **Issue #871** (closed): Measure edge skew between the three full-speed receiver outputs
- **PR #875**: feat: measure edge skew between the three FS receiver outputs on the 45-point grid
- **Issue #869** (closed): DR-0001 Decision 4: a primary UTMI 1.05 copy is retrievable, and the port table names the two data buses the other way round
- **PR #889**: docs: propose the UTMI 1.05 port-table reconciliation as record 0014
- **Issue #881** (closed): signoff/README.md item 8 restates the characterization pin with a stale hash, and nothing guards it
- **PR #887**: fix: correct stale signoff README hash, guard abbreviated hashes
- **Issue #884** (closed): Drop the UTMI synthesis driver's dependency on the post-layout driver
- **PR #888**: refactor: take the synth driver's record selector from run_flow

### 2026-12-21

- **Issue #883** (closed): Share the packet drive and receive helper across the RX and UTMI benches
- **PR #885**: refactor: share the packet drive between RX and UTMI benches
- **Issue #859** (closed): UTMI top: drive the D+ pull-up enable (PU_EN) from usb_utmi_top; a signoff statement claims it is already checked
- **PR #880**: feat: drive the D+ pull-up enable from the UTMI top
- **Issue #862** (closed): T1 item 5 (analog), PLL rows 6-01 to 6-03: deliver this block's clock requirement to sky130-pll and re-pin the reference
- **PR #878**: docs: file the PLL requirement on sky130-pll and re-pin the reference
- **Issue #858** (closed): Remove the simulation runner's test-only library path parser
- **PR #876**: refactor: drop sim runner's test-only library path parser
- **Issue #861** (closed): T1 item 5 (digital): propose the UTMI top's I/O timing budget as a decision record
- **PR #870**: docs: propose the UTMI top's I/O timing budget as decision record 0011
- **Issue #863** (closed): Flow lint: accept a two-clock P&R request for usb_utmi_top, the repo-side decision #557 is waiting on
- **PR #873**: feat: accept a two-clock P&R request in the flow record lint
- **PR #856**: refactor: drop unused superseded param from analog layout lint
- **PR #854**: feat: driver pex resistance-network extraction and klt 0.10.9 records
- **Issue #855** (closed): Remove the unused supersession argument from analog layout lint
- **PR #852**: refactor: consolidate record-meta helpers into flow/run_flow.py
- **Issue #583** (closed): Consolidate duplicated record-meta helpers in flow/

### 2026-12-20

- **PR #848**: fix: open the bit-stuffing count on SYNC's final one
- **Issue #846** (closed): Request: count the final SYNC one in the shared bit stuffer and destuffer
- **PR #843**: feat: add 4x falling-edge capture mode to the usb_bit_sync sampler
- **Issue #841** (closed): Request: falling-edge capture schedule for the shared usb_bit_sync sampler

### 2026-12-19

- **Issue #731** (closed): Red main: main-red-fix #730 is still unclaimed

### 2026-12-18

- **PR #838**: ci: install the signoff grader from the recorded toolchain pin
- **Issue #815** (closed): Install the signoff CI grader from the recorded toolchain pin
- **PR #837**: fix: validate stored corner evidence against the Links manifest
- **Issue #673** (closed): Use the Links citation once when linting stored corner records
- **PR #836**: fix: verify the manifest-cited report for digital item 7
- **Issue #807** (closed): Bind digital item 7 verification to the report the manifest cites

### 2026-12-17

- **PR #833**: fix: hash each cited RTL source once per flow lint
- **Issue #829** (closed): Reuse RTL source digests across flow record freshness checks
- **PR #832**: perf: hash the shared UTMI SPEF once per flow lint
- **Issue #828** (closed): Hash the shared UTMI SPEF once per flow lint scan
- **PR #831**: refactor: share citation row validation for analog signoff
- **Issue #830** (closed): Share the citation row-scope check for analog signoff items 5 and 6
- **PR #826**: fix: publish the validated UTMI DRC invocation
- **Issue #824** (closed): Publish the DRC invocation the UTMI record writer validated
- **PR #816**: fix: stop flow lint on the record scan's own missing-dir result
- **Issue #812** (closed): Use the experiment scan result to stop flow lint on missing records
- **PR #817**: fix: skip the disk probe for retained post-layout coverage inputs
- **Issue #813** (closed): Skip repeat file checks when post-layout coverage has the bytes
- **PR #810**: fix(flow): bind UTMI physical evidence to the netlist PAR read
- **Issue #803** (closed): Bind place-and-route summaries to the verified synthesis netlist
- **PR #811**: fix: lint the stored campaign summaries of every sim experiment
- **Issue #806** (closed): sim evidence lint: campaigns/*.md summaries are unchecked outside Monte Carlo experiments
- **PR #808**: fix(flow): mint UTMI post-layout records from the gated envelopes
- **Issue #804** (closed): Reuse the gated envelopes when minting UTMI post-layout records
- **PR #805**: fix: publish the artifact manifest bytes that passed validation
- **Issue #799** (closed): Publish simulation artifact manifests from the bytes validated
- **PR #801**: fix: read the sim harness model library once per preflight
- **Issue #796** (closed): Share the captured ngspice library across PDK checks
- **PR #798**: fix: read each selected Monte Carlo campaign report once
- **Issue #793** (closed): Use one selected Monte Carlo campaign report read for staging and provenance
- **PR #802**: refactor: derive signoff drift diagnostics from the projection
- **Issue #797** (closed): Use the signoff report projection for drift diagnostics
- **PR #795**: refactor: resolve flow lint provenance citations once per record
- **PR #794**: fix: freeze a Monte Carlo run's spec as the bytes it loaded
- **Issue #790** (closed): Resolve flow lint provenance input citations once per record
- **Issue #791** (closed): Freeze the Monte Carlo specification from the bytes the runner loaded
- **PR #788**: refactor: share the corner-matrix byte decoder with the evidence lint
- **PR #786**: fix: judge flow request citations by the bytes the lint decoded
- **PR #784**: refactor: share one evidence staging path between both sim runners
- **PR #780**: fix: freeze a corner run's testbench and matrix as loaded
- **PR #778**: feat(sim): record the driver pex tool refusal on klt 0.10.0
- **PR #777**: Bump Repo Skills 0.26.1 -> 0.29.20
- **Issue #787** (closed): Share the corner-matrix byte decoder between the runner and record lint
- **Issue #782** (closed): Share the artifact staging and upload path for recorded simulations
- **Issue #781** (closed): Use the validated flow request bytes for provenance checks
- **Issue #779** (closed): Freeze corner-run inputs from the bytes the runner loaded
- **PR #825**: refactor: thread flow lint's superseded set into chain warnings
- **PR #823**: fix: stage the nominal UTMI GDS once for the ERC read and record
- **PR #822**: refactor: reuse audited missing clock domains for corner eligibility
- **Issue #821** (closed): Reuse flow lint’s superseded-record set in chain warnings
- **Issue #819** (closed): Stage the nominal UTMI GDS once for ERC and record publishing
- **Issue #818** (closed): Reuse the physical clock audit’s missing-domain result for corner eligibility

### 2026-12-16

- **PR #775**: fix: parse and hash the same mc.json bytes for stored coverage
- **PR #773**: feat(sim): extract the driver pex benches with the resistance graph
- **PR #772**: refactor: share one RTL source inventory across flow record checks
- **Issue #774** (closed): Read live mc.json once for stored Monte Carlo coverage
- **Issue #771** (closed): Share one RTL source inventory across digital flow record checks
- **PR #769**: chore(loom): resync installed Loom to v0.20.144
- **PR #768**: refactor: drop the sim runner's test-only PDK wrappers
- **PR #766**: fix: share one physical-record artifact lookup across signoff checks
- **PR #765**: fix: read the corner matrix and DRC deck coverage once per flow lint
- **PR #763**: fix: read the PDK pin file once per simulation evidence lint
- **Issue #767** (closed): Remove the simulation runner's test-only PDK wrappers
- **Issue #762** (closed): Reuse the nominal UTMI physical record's artifact lookup across signoff checks
- **Issue #761** (closed): Use one read of the corner matrix and DRC coverage in flow lint
- **Issue #759** (closed): Read the PDK pins once during simulation evidence lint
- **PR #598**: chore(loom): resync installed Loom to v0.20.136
- **PR #758**: fix: read each committed Monte Carlo JSON document once in the lint
- **PR #756**: refactor: resolve compared flow report citations once per record
- **PR #754**: fix: read each committed Monte Carlo report once in the mismatch lint
- **PR #752**: fix: read an item 7 report's path and digest from one artifact row
- **PR #749**: refactor: share the analog LVS supply correspondence projection
- **Issue #757** (closed): Reuse verified JSON throughout committed Monte Carlo lint
- **Issue #755** (closed): Resolve compared flow evidence report citations once
- **Issue #753** (closed): Use verified Monte Carlo report bytes for lint and sample-set pins
- **Issue #750** (closed): Resolve the item 7 report path and digest from one artifact row
- **Issue #748** (closed): Share the analog LVS supply correspondence projection
- **PR #747**: fix: judge corner evidence JSON from the bytes the file map hashed
- **Issue #745** (closed): Reuse hashed corner evidence JSON when linting committed records

### 2026-12-15

- **PR #744**: perf: split tracked paths once across artifact duplicate scans
- **PR #742**: docs: replace the roadmap's copied status with links to its sources
- **PR #740**: fix: read each committed Monte Carlo deck once in the mismatch lint
- **PR #737**: fix: read each live flow manifest once per lint
- **Issue #743** (closed): Reuse tracked path components across artifact duplicate scans
- **Issue #741** (closed): Remove duplicated evidence and backlog status from the hand-written roadmap
- **Issue #738** (closed): Bind Monte Carlo SPICE skew checks to verified deck bytes
- **Issue #726** (closed): Read each flow record manifest once during lint

- **PR #736**: test: copy each signoff fixture input once per fixture setup
- **PR #735**: test: share the synthetic PEX envelope builder across the PEX suites
- **PR #733**: fix: report malformed string-array elements by full path in the lint
- **Issue #732** (closed): Copy each signoff fixture input once per test
- **Issue #734** (closed): Share the synthetic PEX envelope builder across tests
- **Issue #730** (closed): Restore evidence lint on main for malformed design.sources entries

- **PR #702**: fix: report a wrong-shaped nested record-meta block as a finding
- **PR #728**: refactor(sim): drop the unused polarity field from the PEX bench config
- **Issue #693** (closed): Lint crashes on a wrong-shaped nested record-meta block instead of reporting a finding
- **Issue #633** (closed): Remove the unused receiver polarity field from the PEX bench config
- **PR #725**: fix: read each analog evidence record once in the lint
- **Issue #723** (closed): Read stored analog record Markdown once during lint
- **PR #722**: fix: report wrong-typed scalar record leaves as lint findings
- **PR #717**: fix: read the PDK pin file once per flow evidence lint
- **PR #713**: test: gate signoff grader tests on the pinned klt build identity
- **PR #721**: test: remove the duplicate PEX snapshot writer test
- **PR #718**: fix: reuse the historical netlist read for post-layout coverage
- **PR #711**: fix: type-guard record_kind and corner_matrix.committed in the flow record lint
- **PR #712**: fix: derive post-layout clock coverage from the hashed netlist
- **Issue #710** (closed): Flow record lint crashes on 15 more wrong-typed scalar leaves (sweep for #701)
- **Issue #714** (closed): Read the PDK pin file once during flow evidence lint
- **Issue #706** (closed): signoff grader: T1 item-2 analog row grades unmet, failing a klt-gated test that CI always skips
- **Issue #719** (closed): Remove the duplicate PEX snapshot writer test
- **Issue #716** (closed): Read the historical netlist once when linting post-layout clock coverage
- **Issue #701** (closed): Lint crashes on wrong-shaped scalar record-meta values, not only nested blocks
- **Issue #709** (closed): Reuse the checked as-built netlist for clock coverage

- **PR #704**: fix: derive post-layout clock coverage from the hashed SDF bytes
- **PR #708**: fix: share one netlist digest between flow lint rules 8b and 8e
- **Issue #703** (closed): Reuse the provenance-checked SDF for post-layout clock coverage
- **Issue #705** (closed): Hash the standing synthesis netlist once per flow record

- **PR #694**: refactor: share the flow manifest parser between both lint checks
- **PR #690**: fix: read post-layout envelopes once for flow provenance and verdicts
- **PR #700**: fix: read analog layout reports once for provenance and verdict lint
- **PR #698**: fix: resolve flow post-layout citations from the scanned records
- **Issue #689** (closed): Share the flow record manifest parser between both lint checks
- **Issue #686** (closed): Compare UTMI post-layout verdicts using the hashed envelopes
- **Issue #699** (closed): Read analog layout reports once for artifact and verdict checks
- **Issue #696** (closed): Use the selected flow directory for cited physical records

- **PR #688**: fix: decode flow request templates once and report malformed shapes
- **PR #695**: fix: report a non-object record-meta root as a lint finding
- **PR #687**: fix: share one item-6 statement parse across scan and row checks
- **Issue #684** (closed): Parse each physical-flow request once during lint
- **Issue #692** (closed): Lint crashes on a non-object record-meta block instead of reporting a finding
- **Issue #679** (closed): Share the digital Monte Carlo statement between freshness and row checks

- **PR #685**: fix: pin anchored signoff inventories from the bytes regen re-hashed
- **PR #678**: perf: hash each attested netlist once per signoff gate run
- **PR #683**: fix: diagnose a bad item 7 pin from the verified report digest
- **PR #682**: fix: freeze PEX snapshots from validated input bytes
- **Issue #676** (closed): Pin anchored signoff inventories from the bytes used during regeneration
- **Issue #670** (closed): Reuse attested netlist digests across signoff checks
- **Issue #677** (closed): Remove the extra report read from the digital item 7 pin diagnostic
- **Issue #680** (closed): Freeze PEX netlist snapshots from the validated staged bytes
- **PR #671**: fix: share one leaf GDS digest across inventory and native checks
- **PR #675**: refactor: build record-ID lookup once per lint experiment
- **PR #669**: refactor: load each frozen corner matrix once in the evidence lint
- **PR #667**: refactor(sim): share the PEX graders' extracted-corner traversal
- **Issue #663** (closed): Reuse leaf GDS digests across the analog inventory and native signoff checks
- **Issue #672** (closed): Build the flow lint record ID lookup once per experiment
- **Issue #665** (closed): Reuse the validated corner matrix when linting PASS records
- **Issue #664** (closed): Share extracted-corner input handling across PEX graders
- **PR #668**: perf: list each analog leaf's records once per native signoff run
- **Issue #662** (closed): Select each analog leaf’s latest record once
- **PR #661**: fix: read each anchored signoff inventory once per gate run
- **Issue #657** (closed): Hash anchored signoff inventories from the bytes used for member checks
- **PR #660**: refactor: reuse verified digests when minting post-layout records
- **Issue #650** (closed): Reuse verified artifact digests when minting UTMI post-layout records
- **PR #655**: perf: hash each spec source once per signoff gate run
- **Issue #648** (closed): Read the shared specification once per signoff gate run
- **PR #656**: fix: parse each campaign store manifest once per item-6 signoff pass
- **Issue #649** (closed): Use one campaign snapshot for paired yield citations
- **PR #659**: fix: read physical reports once for flow provenance and verdict lint
- **Issue #652** (closed): Read physical reports once for flow provenance and verdict lint
- **PR #658**: refactor(flow): share request filenames and STA order in UTMI driver
- **Issue #647** (closed): Share request filenames and STA order in the real UTMI dry run and runner
- **PR #622**: fix: stage and freeze the PEX inputs named by each request
- **Issue #620** (closed): Remove duplicate PEX deck and shim settings from the leaf runner
- **PR #654**: perf: hash each analog leaf GDS once per native signoff run
- **Issue #644** (closed): Share each analog leaf GDS digest across native signoff reports
- **PR #646**: fix: read each committed simulation evidence manifest once
- **Issue #641** (closed): Read each committed simulation evidence manifest once
- **PR #638**: fix: validate signoff evidence envelopes from a single read
- **Issue #632** (closed): Validate inventory-backed evidence envelopes from a single read
- **PR #651**: fix: read GDS and PDK pin file once per analog layout record build
- **Issue #642** (closed): Reuse GDS and PDK pin reads when minting analog layout records
- **PR #645**: perf: hash each digital UTMI artifact once per signoff gate run
- **Issue #639** (closed): Reuse routed GDS and netlist digests across digital T1 checks
- **PR #640**: fix: hash each item 1 inventory from the bytes signoff parses
- **PR #635**: refactor: verify shared analog LVS reports once per native gate run
- **PR #637**: fix: read each cited artifact manifest once in the evidence lint
- **PR #629**: perf: scan the nominal UTMI records once per signoff gate run
- **Issue #636** (closed): Hash item 1 source inventories from the bytes signoff parses
- **Issue #631** (closed): Verify the shared analog LVS reports once per signoff run
- **Issue #630** (closed): Read each cited simulation artifact manifest once
- **Issue #624** (closed): Read nominal UTMI records once per digital signoff run
- **PR #626**: fix: reuse one item 9 inventory parse for signoff hash and completeness
- **PR #628**: test(signoff): restore the store-manifest read-count check
- **PR #619**: fix: read each store-backed signoff manifest once in its resolver
- **Issue #623** (closed): Use one item 9 inventory parse for member hashes and completeness
- **Issue #627** (closed): Restore the signoff store-manifest read-count test on main
- **Issue #617** (closed): Read the artifact-store manifest once per item 6 yield citation
- **PR #618**: refactor: save the signoff manifest once per regeneration
- **PR #612**: fix: hash and decode one read of each item 7 envelope
- **PR #615**: fix: verify each cited digital native envelope once in signoff
- **PR #614**: fix(flow): read each record once for manifest digest and metadata
- **PR #611**: fix: read each store-backed signoff report once in its resolver
- **Issue #616** (closed): Write the signoff manifest once during regeneration
- **Issue #609** (closed): Read each digital post-layout signoff envelope once
- **Issue #613** (closed): Verify the LVS report shared by digital items 4 and 11 once
- **Issue #610** (closed): Read each flow evidence record once for hashing and parsing
- **Issue #607** (closed): Read each store-backed analog signoff report once
- **PR #605**: refactor: reuse the record-meta parser for post-layout citations
- **PR #603**: refactor(flow): make check_physical_item5 the sole owner of item-5 eligibility
- **PR #601**: refactor: route signoff item 1 set pins through _set_digest
- **Issue #604** (closed): Reuse the flow metadata parser when validating a post-layout citation
- **Issue #602** (closed): Validate physical item-5 eligibility once per claim
- **Issue #600** (closed): Reuse the signoff input-set digest for item 1 attestations

### 2026-12-13

- **PR #595**: feat(analog): decide sky130 substrate isolation in five leaf ERC runs
- **PR #594**: refactor(layout): derive analog LVS reference from native request
- **PR #588**: chore(loom): resync installed Loom to v0.20.125
- **Issue #592** (closed): Derive the analog LVS record reference from the native request
- **Issue #591** (closed): T1 item 11 — make analog substrate isolation decidable on the five leaf cells

### 2026-12-11

- **PR #586**: refactor(flow): derive corner lint coverage from request schemas
- **Issue #585** (closed): Derive PDK corner lint coverage from request schemas
- **PR #581**: refactor(flow): share the hold-slack rule within physical record lint
- **Issue #582** (closed): flow: collapse duplicated record-meta reader and PDK Verilog lookup into shared helpers
- **Issue #580** (closed): Share the hold-slack rule within physical record lint

### 2026-12-10

- **PR #579**: refactor(flow): reuse the post-layout FV summary in record lint
- **Issue #577** (closed): Reuse the post-layout FV summary in evidence lint
- **PR #574**: fix(flow): record the DRC runner that actually ran in UTMI physical records
- **PR #576**: refactor: reuse _latest_nominal_record in digital signoff checks
- **PR #571**: fix: keep UTMI synthesis supersession within its record kind
- **PR #572**: ci: use the tested PR merge commit’s first parent for evidence lint
- **Issue #573** (closed): Use the recorded DRC invocation as the real UTMI runner source
- **Issue #575** (closed): Reuse the nominal UTMI record lookup across digital signoff checks
- **Issue #570** (closed): Share kind-aware record selection across the real UTMI flow drivers
- **Issue #535** (closed): Drop the extra Git fetch from the pull-request evidence lint

### 2026-12-08

- **PR #566**: feat: SDF-annotated post-layout verification of usb_utmi_top, cited as 7.digital
- **Issue #209** (closed): T1 item 7 (post-layout verification, digital partition): SDF-annotated re-run of the UTMI cocotb suite on the routed usb_utmi_top netlist
- **Issue #105** (closed): Digital T1 items 3, 4, 11 (and 5): place and route the real UTMI datapath and commit DRC, LVS, ERC and timing evidence
- **PR #564**: feat(signoff): cite routed usb_utmi_top DRC, LVS and power evidence as 3/4/11.digital
- **Issue #118** (closed): Real UTMI signoff: native artifact freshness and digital-only T1 citations
- **PR #562**: feat(signoff): cite the routed usb_utmi_top GDS as 2.digital with a regeneration claim
- **Issue #207** (closed): T1 item 2 (layout, digital partition): cite the routed usb_utmi_top GDS as 2.digital with an artifact-anchored envelope
- **PR #560**: chore(loom): resync installed Loom to v0.20.112
- **PR #559**: refactor(flow): share the synthesis request resolver across the UTMI drivers
- **Issue #558** (closed): Share synthesis request resolution across the UTMI drivers
- **PR #556**: feat(flow): real UTMI top six-corner physical evidence, two-clock STA coverage and physical record lint
- **Issue #117** (closed): Real UTMI physical evidence: six-corner layout, DRC, LVS, ERC and timing coverage

### 2026-12-07

- **PR #554**: refactor(flow): share PAR/STA/LVS request resolvers across UTMI drivers
- **PR #552**: chore(loom): resync installed Loom to v0.20.108
- **Issue #553** (closed): Share PAR, STA and LVS request resolution across UTMI drivers
- **PR #550**: refactor(flow): share extract/DRC argv builders across UTMI drivers
- **PR #548**: feat(flow): real-top stage 2-6 physical driver and request templates
- **Issue #549** (closed): Share extraction and DRC command builders between the UTMI flow drivers
- **Issue #116** (closed): Real UTMI physical flow: add stage 2–6 driver and request templates
- **PR #544**: fix(signoff): resolve item-6 yield pins through one shared resolver
- **PR #546**: fix(signoff): stop the gate before regen or grading on a rejected grader
- **Issue #132** (closed): Worker klt tool venv still lacks cocotb_tools: pre-PR gate cannot pass on fleet hosts (recurrence of #94)
- **Issue #542** (closed): Use one item 6 yield-pin resolver for signoff checks and regeneration
- **Issue #545** (closed): Stop signoff checks before grading with a rejected KLT build
- **PR #541**: chore(loom): resync installed Loom to v0.20.103
- **PR #538**: fix(verification): bind stored mismatch table and corner checks to the Links manifest
- **PR #540**: refactor(signoff): deduplicate the analog spec-row validation
- **Issue #537** (closed): Use one manifest for stored mismatch table and corner checks
- **Issue #533** (closed): Share the analog specification row validation in the signoff gate
- **Issue #529** (closed): Untrack the 30 leaf-level analog check reports: byte-identical to the frozen flow artifacts and read by nothing
- **Issue #523** (closed): Drop the dangling `worktree:return` npm script: it names a retired Loom helper and nothing cites it
- **PR #536**: chore(signoff): unpin signoff/check.py and flow/check_records.py from the item-10 inventory
- **PR #534**: refactor(verification): keep UTMI test clock tasks local to the tests that restart them
- **PR #532**: chore(layout): untrack the leaf-level analog check reports
- **PR #530**: fix: re-attest design sources and pair power-delivery evidence by leaf
- **PR #528**: fix: remove the retired worktree:return npm script
- **PR #527**: feat(signoff): cite the six limit-carrying corner reports store-pinned for item 5
- **PR #524**: signoff: cite driver and D+ pull-up yield reports store-pinned; re-pin grader to klt 0.10.0
- **PR #522**: chore(loom): resync installed Loom to v0.20.101
- **Issue #531** (closed): Keep UTMI test clock tasks local to the tests that restart them
- **Issue #526** (closed): Remove the gate's own source from the T1 item-10 inventory: 16 of the last 38 re-pins touched nothing but lint edits
- **Issue #525** (closed): Signoff: recover the two T1 rows the klt 0.10.0 re-pin regraded (item 1 attest provenance, item 11 analog grouped citations)
- **Issue #458** (closed): T1 item 5 (analog) Part B: re-point the 5.analog citations at the stored limit-carrying envelopes
- **Issue #331** (closed): T1 item 6 (analog): cite the driver-matching and D+ pull-up klt yield reports in the manifest (6-06, 6-14)

### 2026-12-05

- **PR #518**: chore(loom): resync installed Loom to v0.20.92

### 2026-12-04

- **PR #516**: fix: derive check-ci's klt-missing skip warning from the request glob
- **PR #515**: chore(loom): resync installed Loom to v0.20.87
- **PR #514**: ci: install klt with its functional-verification extra
- **Issue #511** (closed): Use the request glob to describe skipped RTL coverage
- **Issue #513** (closed): Install klt with its functional-verification extra in CI
- **PR #510**: chore(loom): resync installed Loom to v0.20.86
- **PR #508**: chore(loom): resync installed Loom to v0.20.84

### 2026-12-03

- **PR #504**: test: consolidate record edit, re-stamp, lint into edit_and_lint
- **Issue #502** (closed): Consolidate the 23 single-record edit and lint sequences in the flow tests

### 2026-11-30

- **PR #483**: chore(loom): resync installed Loom to v0.20.59

### 2026-11-29

- **PR #482**: fix: share tb.json check grading across pull-up pex and spec_limits
- **PR #480**: chore: resync installed Loom surfaces
- **Issue #481** (closed): Share results.scaled_measurements and results.rule_problems across dplus-pullup-pex and spec_limits

### 2026-11-26

- **PR #474**: fix(sim): grade extracted receivers with schematic bench rules
- **Issue #473** (closed): Share the receiver grading rules so PEX rejects invalid voltages on D+ and D−
- **PR #476**: refactor(verification): share one bounded TX line-state sampler across both TX suites
- **Issue #475** (closed): Share the bounded TX line-state sampler across the serializer and UTMI-top tests
- **Issue #86** (closed as not planned): README: embed the fleet burndown chart (one line)
- **Issue #84** (closed): Guard trigger review: worktree-write-confinement DENY on /tmp scratch ERC comparison command (refine or confirm fixed)

### 2026-11-25

- **PR #472**: fix: start successive USB TX packets at SYNC bit zero
- **Issue #468** (closed): Share the TX framer bit counter and correct SYNC on successive packets
- **PR #470**: docs: link post-layout results for all five analog leaves and refresh signoff pins
- **Issue #469** (closed): Correct the root README’s post-layout coverage and refresh its item-10 signoff pin

### 2026-11-24

- **PR #466**: test: scope dplus-pullup sandboxes to testbench plus the record under test
- **Issue #460** (closed): Scope dplus-pullup and resistor-sets test sandboxes to testbench plus the single record under test
- **PR #418**: refactor(sim): parse the ngspice library once per PVT preflight
- **Issue #413** (closed): Parse ngspice library sections once per simulation preflight
- **PR #417**: fix: restructure dplus_pullup ladder interconnect so post-layout trim codes reach the 1.5k window

### 2026-11-23

- **PR #452**: feat(sim): finish Part A -- rows 6-11/6-14 limits in klt sim for the last three benches
- **PR #405**: fix: declare one-sided receiver negative controls not_applicable so item 6 rows 6-09/6-11 grade met
- **Issue #402** (closed): T1 item 6 (analog): rows 6-09 and 6-11 fail on undetected negative controls; give each measurement a detecting control or a declared not_applicable one and re-derive the yield reports
- **Issue #401** (closed): T1 item 5 (analog): finish the three remaining 45-point bench runs with spec limits in klt sim
- **PR #457**: fix: report true interval count in RxActive EOP-window assertion message
- **PR #455**: test: stub tool_version/_git in resistor-sets sandbox and guard against subprocess launches
- **PR #454**: test: stub klt/git lookups in the sim sandbox fixture
- **Issue #453** (closed): test_resistor_sets.sandbox still launches real klt --version and git (same gap as #447)
- **Issue #451** (closed): Wrong interval count in _assert_rxactive_eop_window's disjoint-interval assertion message
- **Issue #447** (closed): Stub tool_version and _git in test_harness.sandbox and drop the subprocess passthrough
- **PR #450**: test(usb_rx): bound RxActive EOP deassertion by an independent window, not the trace's own shape
- **PR #449**: test(sim): route receiver 225-point variant reports through synthetic_report
- **PR #448**: test: share the synthetic campaign builder in mismatch-store tests
- **PR #446**: feat(sim): map diff-receiver-sensitivity row 6-09 limits; 45-point re-run with envelope-graded bounds
- **PR #445**: feat: warn on forked supersede chains and duplicate same-sha record tips
- **Issue #444** (closed): Share the synthetic campaign builder in mismatch-store tests
- **PR #443**: fix: keep spec-limit unit metadata consistent with the numbers it describes
- **Issue #442** (closed): check_records.py should flag forked supersede chains and duplicate same-sha tips
- **Issue #441** (closed): Replace the circular RxActive end-of-packet assertion in the receive test
- **PR #440**: docs: point analog LVS citations at the manifest-cited 6beff8e records
- **Issue #439** (closed): Build 225-point synthetic reports in receiver tests through conftest.synthetic_report
- **Issue #438** (closed): Analog-layout evidence lineage: README cites an uncited record set, stale 10-of-22 count, and a forked supersede chain from a double mint
- **PR #437**: test: pin find_row_x's chosen PMOS-row offset per leaf to exact equality
- **Issue #435** (closed): diff-driver-pex static record: the "97%" attribution figure understates its own table (98.9%)
- **Issue #434** (closed): find_row_x: the receivers' chosen PMOS-row offset rests on 1.09e-12 um of `start += GRID` float drift
- **Issue #426** (closed): Fold sim/diff-driver-pex/run.py onto the shared leaf pex runner and exact-pair gate once #416 lands
- **Issue #424** (closed): spec_limits: emitted `unit` describes raw-unit `limits` with the display unit (record table reads "4e-09 … 2e-08 ns")
- **PR #421**: fix: absorb the xhigh serpentine snap residual in one U-turn so bias resistors draw exact netlist lengths
- **PR #416**: sim: add diff-driver-pex post-layout bench for the differential_driver leaf
- **Issue #406** (closed): Reconcile xhigh poly bias resistor lengths in the driver and three receivers

### 2026-11-22

- **PR #433**: perf(layout): draw-free find_row_x() replaces throwaway Canvas churn in the PMOS row search
- **Issue #432** (closed): Stop constructing throwaway Canvas layouts inside the analog PMOS row placement search
- **PR #430**: perf(sim): scope committed_duplicates to run_dir before statting or hashing
- **PR #427**: refactor(sim): share one leaf pex runner and its exact-pair gate
- **PR #423**: feat(sim): map driver-signal-quality rows 6-06/6-07 limits; 45-point re-run with envelope-graded bounds
- **PR #422**: fix: fail spec_limits cross_check closed on unrecognised envelope statuses
- **PR #420**: refactor: share the D+ and D− single-ended receiver PEX runner
- **PR #411**: feat(sim): generate spec-row limits in the klt sim request; driver-static limit-carrying 45-point re-run (rows 6-04, 6-05)
- **Issue #428** (closed): Scope artifact_manifest.committed_duplicates to run_dir before statting and hashing tracked files
- **Issue #425** (closed): Consolidate the remaining klt pex leaf runners onto one shared harness and retire diff-receiver-pex's inline count-only equivalence gate
- **Issue #419** (closed): Share the D+ and D− single-ended receiver PEX runner
- **Issue #412** (closed): spec_limits.cross_check: an envelope limit status that is neither pass nor fail is silently uncounted

### 2026-11-21

- **PR #415**: feat: klt pex post-layout records for the single-ended receivers (PASS) and the D+ pull-up (FAIL, layout follow-up #414)
- **PR #407**: feat: grade analog leaves with curated LVS and passive geometry checks
- **Issue #400** (closed): T1 items 4 and 11 (analog): probe the curated klt lvs engine on the five leaves and record, per leaf, which LVS route can be graded met
- **Issue #403** (closed): T1 item 7 (analog): klt pex reports for the se_receiver_dp, se_receiver_dm and dplus_pullup leaves
- **Issue #414** (open): dplus_pullup layout iteration: poly-head parasitics push every trim code above the ratified window (the FAIL post-layout record's follow-up)
- 2AMLogic/klayout-tools#6990 (open, upstream): klt pex errors the whole envelope on a DUT-internal-node measurement (no portable-subset option)

### 2026-11-20

- **PR #409**: chore(signoff): re-pin grader to klayout-tools 0.9.2 and regrade
- **Issue #410** (closed): signoff CI: read the grading klt pin from signoff/toolchain.json instead of a third hand-edited copy
- **Issue #399** (closed): Re-pin the signoff grader from klt 0.9.1 to the 0.9.2 release and regrade (item 3 analog grades met, 9 -> 10 of 22)
- **Issue #193** (closed): Adopt the common artifact store for sim evidence (manifests in git, bytes via klt artifact)

### 2026-11-18

- **PR #396**: ci: run on merge_group and fail closed on its base ref
- **Issue #322** (closed): layout/analog: res_generic_po hardcodes head=0.8 while callers keep RES_HEAD; unused import re in differential_driver/gen.py

### 2026-11-17

- **PR #392**: feat(flow): require a netlist-delta disclosure on superseding records (rule 8f)
- **Issue #387** (closed): Minting a utmi-top record under a newer klt silently rewrites the committed netlist inside an unrelated PR
- **Issue #270** (closed): signoff item-10 README pin goes stale on every automated Guide README edit (3rd recurrence of #180/#181)
- **PR #390**: refactor(layout): hoist conflicts() and the met3 trunk/via-stack loop into gen_common
- **Issue #339** (closed): Deduplicate analog layout generators: conflicts() and net-routing loop copied into three gen files
- **PR #389**: chore(loom): resync installed Loom to v0.19.1306
- **PR #388**: refactor(verification): fold test_usb_rx expected_rx_bytes into usbfs.byte_stream_for_scenario
- **Issue #386** (closed): Fold test_usb_rx.py's expected_rx_bytes into usbfs.scenarios.byte_stream_for_scenario (third copy)
- **PR #385**: layout: deduplicate differential_driver's Ports and mos into gen_common
- **Issue #274** (closed): Deduplicate analog device geometry: differential_driver/gen.py keeps a second copy of gen_common's Ports and mos
- **PR #285**: refactor(verification): move the raw-mode and byte-stream reference helpers into usbfs
- **Issue #284** (closed): Mint a new utmi-top flow record after the #275 verification-helper dedup
- **Issue #275** (closed): Deduplicate the raw-mode / byte-stream reference helpers duplicated across two TX testbenches

- **PR #383**: docs(porting-plan): fold per-block tracking links into Done cells
- **Issue #378** (closed): docs/porting-plan.md rows 132-135 have one cell more than their 7-column header: the trailing issue-link cell is silently dropped on the forge
- **PR #381**: docs: count all three pytest legs in signoff grading recipe
- **Issue #377** (closed): signoff/README.md undercounts which check:all legs need pytest (legs 1 and 3 -> also leg 4's layer 1)
- **PR #380**: test(signoff): couple the pins-refresh hint's install line to the README recipe
- **Issue #379** (closed): Nothing couples check.py's pins-refresh install line to signoff/README.md's recipe
- **PR #376**: fix(signoff): defer pins-refresh hint PATH rules to the README recipe
- **Issue #348** (closed): signoff/check.py's pins-refresh hint still prints the venv-bin PATH form that signoff/README.md now forbids
- **PR #375**: docs: escape table-cell pipes that truncate two rows on the forge
- **Issue #371** (closed): signoff/README.md item-6 analog row: unescaped | truncates most of the cell on GitHub render
- **PR #374**: docs: add a pytest-less-host form to the signoff re-run recipe
- **Issue #349** (closed): npm run check:all cannot complete on fleet workers whose host python3 has no pytest

### 2026-11-16

- **PR #372**: docs(spec): list sim/README.md prose in DR 0008's value-coupled prose checklist
- **Issue #326** (closed): DR 0008: add sim/README.md to the 'prose that must move with the value' list (and clarify the 'two of four corners' parenthetical)
- **PR #330**: chore(loom): resync installed Loom to v0.19.1302
- **PR #369**: docs: scope signoff item-6 record-lint sample-size rule to PASS records
- **Issue #313** (closed): signoff/README.md item 6 overstates the record lint: 'sample_size.verdict other than insufficient is required' holds only for PASS records
- **PR #368**: docs: distinguish grader from CI in signoff item-2 regeneration disclosure
- **Issue #366** (closed): signoff/README.md item 2 still discloses analog regeneration as not re-run; PR #365 made it CI-enforced
- **PR #365**: ci: enforce analog GDS reproducibility in the signoff job
- **PR #364**: lint: check stored records' degraded-mode coverage clause for internal consistency only
- **PR #360**: docs: drop stale restated headline from flow/README.md characterization pointer
- **PR #359**: refactor: delete unread MANIFEST_GLOB and IDLE_STATE constants
- **PR #357**: refactor: remove dead record_kind() and INVENTORY_DIR, re-pin item 10
- **PR #340**: refactor: draw differential_receiver through the shared receiver generator
- **Issue #363** (closed): CI never regenerates the analog leaf GDS: gen.py --check is the only reproducibility oracle and runs by hand
- **Issue #358** (closed): flow/README.md still restates the retired 'zero spec rows have design-anchored evidence' characterization headline
- **Issue #336** (closed): Fold differential_receiver/gen.py build() into the shared receiver generator (~100 duplicated lines)
- **Issue #329** (closed): stored_coverage's clause check couples a landed record's lint verdict to later testbench/mc.json edits
- **Issue #319** (closed): Remove two dead module-level symbols in hash-pinned files: record_kind() and INVENTORY_DIR (carries the item-10 re-pin)
- **Issue #295** (closed): Remove four dead module-level symbols that each shadow a fact the live code re-states inline
- **PR #356**: docs: restate signoff item 8 disclosure to match characterization headline
- **PR #355**: signoff: accept artifact-store-resolved item-6 yield citations in check.py
- **Issue #335** (closed): signoff/README.md item 8 row still paraphrases characterization's old 'zero spec rows' headline
- **PR #351**: docs(signoff): attribute current item 3/6 grades to klt 0.9.1
- **PR #350**: test: share one run-manifest builder for record-render tests
- **PR #346**: signoff: re-pin grading klt from 0.8.0 to the 0.9.1 release and regrade
- **PR #342**: docs(signoff): run every check:all leg via a klt-only wrapper dir on PATH
- **Issue #325** (closed): main's strict required-status-checks policy stalls every approved PR (all 6 are MERGEABLE/BEHIND)
- **Issue #347** (closed): signoff/README.md still attributes current rows to klt 0.8.0 after the 0.9.1 re-pin
- **Issue #344** (closed): Deduplicate the run-manifest literal in sim/tests render_record tests (four hand-written copies)
- **Issue #338** (closed): signoff: the throwaway-grader-venv recipe makes `npm run check:all`'s pytest leg unrunnable
- **Issue #278** (closed): Re-pin the signoff grader from klt 0.8.0 to the 0.9.1 release and regrade
- **PR #341**: docs: repoint disabled-pad above-VDD tracker from closed #130 to DR-0006
- **Issue #334** (closed): design/README.md cites closed #130 as the tracker for the disabled-pad above-VDD current
- **PR #333**: test: pin rule 8e superseded-netlist exemption via superseded-record selector
- **PR #332**: fix: pass --no-provenance-header to klt netlist in checker and exporter
- **PR #328**: runner: share one snapshot-body format; pex bench writes its own snapshot
- **PR #327**: docs(sim): point the klt yield recipe at the PyPI klayout-tools[yield] extra
- **PR #324**: docs(spec): add DR 0008 proposing a 100 ohm xover negative-control load
- **Issue #323** (closed): Lock in the superseded-netlist hash exemption at check_synthesis_only's call site with a test
- **PR #321**: lint: check corner coverage on the stored-evidence mismatch record path
- **Issue #316** (closed): sim/README.md:318 is stale: klt_yield_native IS on PyPI (klt-yield-native 0.1.0, 2026-11-05)
- **Issue #315** (closed): diff-receiver-pex: the pex snapshot convention re-triggers the artifact-manifest gate on every re-run, and freezes a deck with no device cards
- **Issue #311** (closed): design/check_netlist.py reports STALE for every cell on this host (klt/xschem build drift vs the committed netlists)
- **Issue #307** (closed): sim/driver-matching-mismatch: the 180 ohm xover negative control does not trip at sf40v36 (min 1.3035 V vs the 1.3 V floor)
- **Issue #304** (closed): Consolidate the four copies of the pinned-PDK root search and open_pdks revision check
- **Issue #297** (closed): Consolidate the four divergent sha256_file helpers behind one explicit digest contract
- **PR #294**: docs: sync signoff and root README prose to the committed signoff report
- **Issue #293** (closed): Deduplicate the analog layout generators: the sky130 layer table, the GDS CLI epilogue and the poly-resistor builders are copied per block
- **Issue #292** (closed): Corner-coverage declaration is unchecked on the artifact-store record path
- **PR #291**: build: drop the stale `test` script and add the signoff gate to `check:all`
- **Issue #288** (closed): Deduplicate the se_receiver dp/dm testbench specs: the two are one token substitution apart
- **Issue #286** (closed): Deduplicate the three provenance hash-verification loops in flow/check_records.py
- **Issue #282** (closed): Remove the stale `npm test` script and widen `check:all`: both report green for a suite they do not run
- **Issue #279** (closed): signoff/README.md and README.md contradict the committed signoff report (stale analog rows, "6 of 22", #130)
- **Issue #273** (closed): sim/driver-matching-mismatch: run and record the fs100v30 corner (thinnest low-side matching margin, 0.9278)
- **Issue #223** (closed): T1 item 6 (Monte Carlo, analog): mismatch campaigns for the driver rise/fall matching and D+ pull-up ±5% rows
- **Issue #128** (closed): docs(signoff): "How to re-run the grading" never warns about the three wrong-grader traps (false drift, uvx, shared klt) — recipe itself landed in #298
- **PR #310**: refactor(flow): share one provenance hash-verification helper across the three record checks
- **PR #317**: refactor(analog): consolidate the layer table, GDS CLI and poly-resistor builders into gen_common
- **PR #312**: refactor: consolidate the four pinned-PDK root searches into sim/harness/pdk_pin.py
- **PR #309**: sim: record driver-matching-mismatch fs100v30 corner (match FAIL, xover PASS)
- **PR #320**: sim: render the se_receiver dp/dm testbench inputs from one shared source

### 2026-11-15

- **PR #308**: docs(signoff): document the three wrong-grader traps in the re-grading recipe
- **PR #314**: sim: record driver-matching-mismatch fs100v36 corner (match PASS, xover FAIL); state partial driver coverage
- **PR #305**: sim: record driver-matching-mismatch sf40v36 corner (FAIL); state partial driver coverage
- **PR #303**: feat(sim): first klt pex report on the differential_receiver leaf (36/36 rows pass, bodies biased)
- **PR #302**: sim: record driver-matching-mismatch tt corner (PASS); state partial coverage
- **PR #301**: feat(sim): render a one-line note instead of empty detail tables when no corner measured
- **PR #300**: test: share one synthetic klt-report builder across the sim/tests analog modules
- **PR #299**: signoff: declare the item-5 analog row set with cited 45-point envelopes
- **PR #287**: refactor(lint): share one merge-base, fail-closed append-only check between both evidence lints
- **Issue #289** (closed): Deduplicate the synthetic klt-report builders in sim/tests: five hand-rolled copies of one corner envelope, one carrying a dead no-op loop
- **Issue #283** (closed): Simplify record rendering: skip the per-corner and measurement-range tables when no corner produced a measurement
- **Issue #281** (closed): T1 item 7 (post-layout verification, analog): first klt pex report on the differential_receiver leaf
- **Issue #280** (closed): T1 item 5 (corner verification, analog): declare the analog row set and cite the committed klt sim corner envelopes
- **Issue #276** (closed): Remove the duplicate append-only base-ref check in flow/check_records.py: it disagrees with sim/harness/evidence_lint.py and is wrong both ways
- **Issue #272** (closed): sim/driver-matching-mismatch: run and record the sf40v36 corner (thinnest high-side matching margin, 1.0772)
- **Issue #271** (closed): sim/driver-matching-mismatch: run and record the fs100v36 corner (thinnest crossover margin, ~7 mV)
- **Issue #269** (closed): sim/driver-matching-mismatch: run and record the tt corner (Monte Carlo mismatch, driver rise/fall matching + crossover)
- **PR #298**: feat(signoff): grader-free --pins-only mode makes pin staleness locally detectable

### 2026-11-14

- **PR #290**: feat(sim): scope a mismatch record to a declared subset of corners (--corner)
- **Issue #268** (closed): sim/harness: let a mismatch record cover a declared subset of corners (--corner), so a multi-corner campaign can land one corner per PR
- **PR #277**: docs: roadmap as of 2026-11-13

### 2026-11-12

- **PR #265**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-07

- **PR #261**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **PR #258**: refactor: share one analog leaf check runner across the five leaves
- **Issue #233** (closed): Consolidate four near-identical analog run_checks.py into one shared runner
- **PR #256**: feat(signoff): cite analog leaf DRC/LVS/ERC evidence and re-hash native inputs
- **Issue #255** (closed): Cite the five analog leaves' DRC/LVS/ERC evidence as T1 items 2-4 and 11 (analog)

### 2026-11-02

- **PR #249**: feat: pair MIM caps in driver LVS reference and mint record
- **Issue #220** (closed): T1 items 2-4, 11 (analog layout): lay out the differential_driver leaf with DRC, LVS and ERC supply evidence

