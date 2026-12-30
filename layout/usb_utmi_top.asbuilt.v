module usb_utmi_top (Reset,
    RxActive,
    RxError,
    RxValid,
    SuspendM,
    TermSelect,
    TxReady,
    TxValid,
    clk_144,
    Clock,
    clk_utmi,
    dm,
    dp,
    rxd,
    tx_dn,
    tx_dp,
    pullup_en,
    tx_drive_en,
    tx_oe,
    DataIn,
    DataOut,
    LineState,
    OpMode,
    XcvrSelect);
 input Reset;
 output RxActive;
 output RxError;
 output RxValid;
 input SuspendM;
 input TermSelect;
 output TxReady;
 input TxValid;
 input clk_144;
 output Clock;
 input clk_utmi;
 input dm;
 input dp;
 input rxd;
 output tx_dn;
 output tx_dp;
 output pullup_en;
 output tx_drive_en;
 output tx_oe;
 output [7:0] DataIn;
 input [7:0] DataOut;
 output [1:0] LineState;
 input [1:0] OpMode;
 input [1:0] XcvrSelect;

 wire _00_;
 wire _01_;
 wire _02_;
 wire _03_;
 wire _04_;
 wire _05_;
 wire _06_;
 wire _07_;
 wire _08_;
 wire accept_tog_s1;
 wire accept_tog_s2;
 wire accept_tog_s3;
 wire accept_toggle_144;
 wire rst_144_n;
 wire rst_utmi_n;
 wire ser_tx_dn;
 wire ser_tx_dp;
 wire ser_tx_drive_en;
 wire ser_txready;
 wire suspendm_s1;
 wire suspendm_s2;
 wire termsel_s1;
 wire termsel_s2;
 wire txready_144_q;
 wire txvalid_144_q;
 wire txvalid_s1;
 wire txvalid_s2;
 wire txvalid_s3;
 wire \u_rx_path/BusReset ;
 wire \u_rx_path/Suspend ;
 wire \u_rx_path/bit_is_jk ;
 wire \u_rx_path/bit_level ;
 wire \u_rx_path/bit_strobe ;
 wire \u_rx_path/bit_valid ;
 wire \u_rx_path/bus_reset_144 ;
 wire \u_rx_path/data_bit ;
 wire \u_rx_path/data_strobe ;
 wire \u_rx_path/dm_sync ;
 wire \u_rx_path/dp_sync ;
 wire \u_rx_path/out_bit ;
 wire \u_rx_path/rst_144_n ;
 wire \u_rx_path/rst_utmi_n ;
 wire \u_rx_path/rx_active_144 ;
 wire \u_rx_path/rx_byte_valid_144 ;
 wire \u_rx_path/rx_error_144 ;
 wire \u_rx_path/rxd_edge ;
 wire \u_rx_path/stuff_err ;
 wire \u_rx_path/suspend_144 ;
 wire \u_rx_path/u_bit_destuffer/_00_ ;
 wire \u_rx_path/u_bit_destuffer/_01_ ;
 wire \u_rx_path/u_bit_destuffer/_02_ ;
 wire \u_rx_path/u_bit_destuffer/_03_ ;
 wire \u_rx_path/u_bit_destuffer/_04_ ;
 wire \u_rx_path/u_bit_destuffer/_05_ ;
 wire \u_rx_path/u_bit_destuffer/_06_ ;
 wire \u_rx_path/u_bit_destuffer/_07_ ;
 wire \u_rx_path/u_bit_destuffer/_08_ ;
 wire \u_rx_path/u_bit_destuffer/_09_ ;
 wire \u_rx_path/u_bit_destuffer/_10_ ;
 wire \u_rx_path/u_bit_destuffer/_11_ ;
 wire \u_rx_path/u_bit_destuffer/_12_ ;
 wire \u_rx_path/u_bit_destuffer/_13_ ;
 wire \u_rx_path/u_bit_destuffer/_14_ ;
 wire \u_rx_path/u_bit_destuffer/_15_ ;
 wire \u_rx_path/u_bit_destuffer/_16_ ;
 wire \u_rx_path/u_bit_destuffer/_17_ ;
 wire \u_rx_path/u_bit_sync/_00_ ;
 wire \u_rx_path/u_bit_sync/_02_ ;
 wire \u_rx_path/u_bit_sync/_03_ ;
 wire \u_rx_path/u_bit_sync/_04_ ;
 wire \u_rx_path/u_bit_sync/_05_ ;
 wire \u_rx_path/u_bit_sync/_06_ ;
 wire \u_rx_path/u_bit_sync/_07_ ;
 wire \u_rx_path/u_bit_sync/dm_ff1 ;
 wire \u_rx_path/u_bit_sync/dp_ff1 ;
 wire \u_rx_path/u_bit_sync/is_center ;
 wire \u_rx_path/u_bit_sync/rxd_ff1 ;
 wire \u_rx_path/u_bit_sync/rxd_ff2 ;
 wire \u_rx_path/u_nrzi_decoder/_00_ ;
 wire \u_rx_path/u_nrzi_decoder/_01_ ;
 wire \u_rx_path/u_nrzi_decoder/_02_ ;
 wire \u_rx_path/u_nrzi_decoder/_03_ ;
 wire \u_rx_path/u_nrzi_decoder/_04_ ;
 wire \u_rx_path/u_nrzi_decoder/prev_level ;
 wire \u_rx_path/u_rx_cdc/_000_ ;
 wire \u_rx_path/u_rx_cdc/_001_ ;
 wire \u_rx_path/u_rx_cdc/_002_ ;
 wire \u_rx_path/u_rx_cdc/_003_ ;
 wire \u_rx_path/u_rx_cdc/_004_ ;
 wire \u_rx_path/u_rx_cdc/_005_ ;
 wire \u_rx_path/u_rx_cdc/_006_ ;
 wire \u_rx_path/u_rx_cdc/_007_ ;
 wire \u_rx_path/u_rx_cdc/_008_ ;
 wire \u_rx_path/u_rx_cdc/_009_ ;
 wire \u_rx_path/u_rx_cdc/_010_ ;
 wire \u_rx_path/u_rx_cdc/_011_ ;
 wire \u_rx_path/u_rx_cdc/_012_ ;
 wire \u_rx_path/u_rx_cdc/_013_ ;
 wire \u_rx_path/u_rx_cdc/_014_ ;
 wire \u_rx_path/u_rx_cdc/_015_ ;
 wire \u_rx_path/u_rx_cdc/_016_ ;
 wire \u_rx_path/u_rx_cdc/_017_ ;
 wire \u_rx_path/u_rx_cdc/_018_ ;
 wire \u_rx_path/u_rx_cdc/_019_ ;
 wire \u_rx_path/u_rx_cdc/_020_ ;
 wire \u_rx_path/u_rx_cdc/net25 ;
 wire \u_rx_path/u_rx_cdc/net27 ;
 wire \u_rx_path/u_rx_cdc/_023_ ;
 wire \u_rx_path/net41 ;
 wire \u_rx_path/u_rx_cdc/_025_ ;
 wire \u_rx_path/u_rx_cdc/_026_ ;
 wire \u_rx_path/u_rx_cdc/_027_ ;
 wire \u_rx_path/u_rx_cdc/_028_ ;
 wire \u_rx_path/u_rx_cdc/_029_ ;
 wire \u_rx_path/u_rx_cdc/_030_ ;
 wire \u_rx_path/u_rx_cdc/_031_ ;
 wire \u_rx_path/u_rx_cdc/_032_ ;
 wire \u_rx_path/u_rx_cdc/_033_ ;
 wire \u_rx_path/u_rx_cdc/_034_ ;
 wire \u_rx_path/u_rx_cdc/_035_ ;
 wire net46;
 wire \u_tx_serializer/u_framer/net21 ;
 wire \u_rx_path/u_rx_cdc/_038_ ;
 wire \u_rx_path/u_rx_cdc/_039_ ;
 wire \u_rx_path/u_rx_cdc/net24 ;
 wire \u_rx_path/u_rx_cdc/_041_ ;
 wire \u_rx_path/u_rx_framer/net38 ;
 wire clknet_leaf_4_clk_144;
 wire \u_rx_path/u_rx_cdc/_044_ ;
 wire \u_rx_path/u_rx_cdc/_045_ ;
 wire \u_rx_path/u_rx_cdc/_046_ ;
 wire \u_rx_path/u_rx_cdc/_047_ ;
 wire \u_rx_path/u_rx_cdc/_048_ ;
 wire \u_rx_path/u_rx_cdc/_049_ ;
 wire \u_rx_path/u_rx_cdc/_050_ ;
 wire \u_rx_path/u_rx_cdc/_051_ ;
 wire \u_rx_path/u_rx_cdc/_052_ ;
 wire \u_rx_path/u_rx_cdc/_053_ ;
 wire \u_rx_path/u_rx_cdc/_054_ ;
 wire \u_rx_path/u_rx_cdc/_055_ ;
 wire \u_rx_path/u_rx_cdc/_056_ ;
 wire \u_rx_path/u_rx_cdc/_057_ ;
 wire \u_rx_path/u_rx_cdc/_058_ ;
 wire \u_rx_path/u_rx_cdc/_059_ ;
 wire \u_rx_path/u_rx_cdc/_060_ ;
 wire \u_rx_path/u_rx_cdc/_061_ ;
 wire \u_rx_path/u_rx_cdc/_062_ ;
 wire \u_rx_path/u_rx_cdc/_063_ ;
 wire clknet_leaf_6_clk_144;
 wire \u_rx_path/u_rx_cdc/_065_ ;
 wire \u_rx_path/u_rx_cdc/_066_ ;
 wire \u_rx_path/u_rx_cdc/_067_ ;
 wire \u_rx_path/u_rx_cdc/net37 ;
 wire \u_rx_path/u_rx_cdc/_069_ ;
 wire \u_rx_path/u_rx_cdc/net36 ;
 wire \u_rx_path/u_rx_cdc/_071_ ;
 wire \u_rx_path/u_rx_cdc/_072_ ;
 wire \u_rx_path/u_rx_cdc/_073_ ;
 wire \u_rx_path/u_rx_cdc/_074_ ;
 wire \u_rx_path/u_rx_cdc/_075_ ;
 wire \u_rx_path/u_rx_cdc/_076_ ;
 wire \u_rx_path/u_rx_cdc/_077_ ;
 wire \u_rx_path/u_rx_cdc/_078_ ;
 wire \u_rx_path/u_rx_cdc/_079_ ;
 wire \u_rx_path/u_rx_cdc/_080_ ;
 wire \u_rx_path/u_rx_cdc/_081_ ;
 wire \u_rx_path/u_rx_cdc/_082_ ;
 wire \u_rx_path/u_rx_cdc/_083_ ;
 wire \u_rx_path/u_rx_cdc/_084_ ;
 wire \u_rx_path/u_rx_cdc/_085_ ;
 wire \u_rx_path/u_rx_cdc/_086_ ;
 wire \u_rx_path/u_rx_cdc/_087_ ;
 wire \u_rx_path/u_rx_cdc/_088_ ;
 wire \u_rx_path/u_rx_cdc/_089_ ;
 wire \u_rx_path/u_rx_cdc/_090_ ;
 wire \u_rx_path/u_rx_cdc/_091_ ;
 wire \u_rx_path/u_rx_cdc/_092_ ;
 wire \u_rx_path/u_rx_cdc/_093_ ;
 wire \u_rx_path/u_rx_cdc/_094_ ;
 wire \u_rx_path/u_rx_cdc/_095_ ;
 wire \u_rx_path/u_rx_cdc/_096_ ;
 wire \u_rx_path/u_rx_cdc/_097_ ;
 wire \u_rx_path/u_rx_cdc/_098_ ;
 wire \u_rx_path/u_rx_cdc/_099_ ;
 wire \u_rx_path/u_rx_cdc/_100_ ;
 wire \u_rx_path/u_rx_cdc/_101_ ;
 wire \u_rx_path/u_rx_cdc/_102_ ;
 wire \u_rx_path/u_rx_cdc/_103_ ;
 wire \u_rx_path/u_rx_cdc/_104_ ;
 wire \u_rx_path/u_rx_cdc/_105_ ;
 wire \u_rx_path/u_rx_cdc/_106_ ;
 wire \u_rx_path/u_rx_cdc/_107_ ;
 wire \u_rx_path/u_rx_cdc/_108_ ;
 wire \u_rx_path/u_rx_cdc/_109_ ;
 wire \u_rx_path/u_rx_cdc/_110_ ;
 wire \u_rx_path/u_rx_cdc/_111_ ;
 wire \u_rx_path/u_rx_cdc/_112_ ;
 wire \u_rx_path/u_rx_cdc/_113_ ;
 wire \u_rx_path/u_rx_cdc/_114_ ;
 wire \u_rx_path/u_rx_cdc/busreset_s1 ;
 wire \u_rx_path/u_rx_cdc/fifo_rst_n ;
 wire \u_rx_path/u_rx_cdc/full_next ;
 wire \u_rx_path/u_rx_cdc/full_q ;
 wire clknet_leaf_5_clk_144;
 wire \u_rx_path/u_rx_cdc/rxactive_hold_144 ;
 wire \u_rx_path/u_rx_cdc/rxactive_hold_next ;
 wire \u_rx_path/u_rx_cdc/rxactive_s1 ;
 wire \u_rx_path/u_rx_cdc/rxerror_held_144 ;
 wire \u_rx_path/u_rx_cdc/rxerror_s1 ;
 wire \u_rx_path/u_rx_cdc/suspend_s1 ;
 wire \u_rx_path/u_rx_framer/_000_ ;
 wire \u_rx_path/u_rx_framer/_001_ ;
 wire \u_rx_path/u_rx_framer/_002_ ;
 wire \u_rx_path/u_rx_framer/_003_ ;
 wire \u_rx_path/u_rx_framer/_004_ ;
 wire \u_rx_path/u_rx_framer/_005_ ;
 wire \u_rx_path/u_rx_framer/_006_ ;
 wire \u_rx_path/u_rx_framer/_007_ ;
 wire \u_rx_path/u_rx_framer/_008_ ;
 wire \u_rx_path/u_rx_framer/_009_ ;
 wire \u_rx_path/u_rx_framer/_010_ ;
 wire \u_rx_path/u_rx_framer/_011_ ;
 wire \u_rx_path/u_rx_framer/_012_ ;
 wire \u_rx_path/u_rx_framer/_013_ ;
 wire \u_rx_path/u_rx_framer/_014_ ;
 wire \u_rx_path/u_rx_framer/_015_ ;
 wire \u_rx_path/u_rx_framer/_016_ ;
 wire \u_rx_path/u_rx_framer/_017_ ;
 wire \u_rx_path/u_rx_framer/_018_ ;
 wire \u_rx_path/u_rx_framer/_019_ ;
 wire \u_rx_path/u_rx_framer/_020_ ;
 wire \u_rx_path/u_rx_framer/_021_ ;
 wire \u_rx_path/u_rx_framer/_022_ ;
 wire \u_rx_path/u_rx_framer/_023_ ;
 wire \u_rx_path/u_rx_framer/_024_ ;
 wire \u_rx_path/u_rx_framer/_025_ ;
 wire \u_rx_path/u_rx_framer/_026_ ;
 wire \u_rx_path/u_rx_framer/_027_ ;
 wire \u_rx_path/u_rx_framer/_028_ ;
 wire \u_rx_path/u_rx_framer/_029_ ;
 wire \u_rx_path/u_rx_framer/_030_ ;
 wire \u_rx_path/u_rx_framer/_031_ ;
 wire \u_rx_path/u_rx_framer/_032_ ;
 wire \u_rx_path/u_rx_framer/_033_ ;
 wire \u_rx_path/u_rx_framer/_034_ ;
 wire \u_rx_path/u_rx_framer/_035_ ;
 wire \u_rx_path/u_rx_framer/_036_ ;
 wire \u_rx_path/u_rx_framer/_037_ ;
 wire \u_rx_path/u_rx_framer/_038_ ;
 wire \u_rx_path/u_rx_framer/_039_ ;
 wire \u_rx_path/u_rx_framer/_040_ ;
 wire \u_rx_path/u_rx_framer/_041_ ;
 wire \u_rx_path/u_rx_framer/_042_ ;
 wire \u_rx_path/u_rx_framer/_043_ ;
 wire \u_rx_path/u_rx_framer/_044_ ;
 wire \u_rx_path/u_rx_framer/_045_ ;
 wire \u_rx_path/u_rx_framer/_046_ ;
 wire \u_rx_path/u_rx_framer/_047_ ;
 wire \u_rx_path/u_rx_framer/_048_ ;
 wire \u_rx_path/u_rx_framer/_049_ ;
 wire \u_rx_path/u_rx_framer/_050_ ;
 wire \u_rx_path/u_rx_framer/_051_ ;
 wire \u_rx_path/u_rx_framer/_052_ ;
 wire \u_rx_path/u_rx_framer/_053_ ;
 wire \u_rx_path/u_rx_framer/_054_ ;
 wire \u_rx_path/u_rx_framer/_055_ ;
 wire \u_rx_path/u_rx_framer/_056_ ;
 wire \u_rx_path/u_rx_framer/_057_ ;
 wire \u_rx_path/u_rx_framer/_058_ ;
 wire \u_rx_path/u_rx_framer/_059_ ;
 wire \u_rx_path/u_rx_framer/_060_ ;
 wire \u_rx_path/u_rx_framer/_061_ ;
 wire \u_rx_path/u_rx_framer/_062_ ;
 wire \u_rx_path/u_rx_framer/_063_ ;
 wire \u_rx_path/u_rx_framer/_064_ ;
 wire \u_rx_path/u_rx_framer/_065_ ;
 wire \u_rx_path/u_rx_framer/_066_ ;
 wire \u_rx_path/u_rx_framer/_067_ ;
 wire \u_rx_path/u_rx_framer/_068_ ;
 wire \u_rx_path/u_rx_framer/_069_ ;
 wire \u_rx_path/u_rx_framer/_070_ ;
 wire \u_rx_path/u_rx_framer/_071_ ;
 wire \u_rx_path/u_rx_framer/_072_ ;
 wire \u_rx_path/u_rx_framer/_073_ ;
 wire \u_rx_path/u_rx_framer/_074_ ;
 wire \u_rx_path/u_rx_framer/_075_ ;
 wire \u_rx_path/u_rx_framer/_076_ ;
 wire \u_rx_path/u_rx_framer/_077_ ;
 wire \u_rx_path/u_rx_framer/_078_ ;
 wire \u_rx_path/u_rx_framer/_079_ ;
 wire \u_rx_path/u_rx_framer/_080_ ;
 wire \u_rx_path/u_rx_framer/_081_ ;
 wire \u_rx_path/u_rx_framer/_082_ ;
 wire \u_rx_path/u_rx_framer/_083_ ;
 wire \u_rx_path/u_rx_framer/_084_ ;
 wire \u_rx_path/u_rx_framer/_085_ ;
 wire \u_rx_path/u_rx_framer/_086_ ;
 wire \u_rx_path/u_rx_framer/_087_ ;
 wire \u_rx_path/u_rx_framer/_088_ ;
 wire \u_rx_path/u_rx_framer/_089_ ;
 wire \u_rx_path/u_rx_framer/_090_ ;
 wire \u_rx_path/u_rx_framer/_091_ ;
 wire \u_rx_path/u_rx_framer/_092_ ;
 wire \u_rx_path/u_rx_framer/_093_ ;
 wire \u_rx_path/u_rx_framer/_094_ ;
 wire \u_rx_path/u_rx_framer/_095_ ;
 wire \u_rx_path/u_rx_framer/_096_ ;
 wire \u_rx_path/u_rx_framer/_097_ ;
 wire \u_rx_path/u_rx_framer/_098_ ;
 wire \u_rx_path/u_rx_framer/_099_ ;
 wire \u_rx_path/u_rx_framer/_100_ ;
 wire \u_rx_path/u_rx_framer/_101_ ;
 wire \u_rx_path/u_rx_framer/_102_ ;
 wire \u_rx_path/u_rx_framer/_103_ ;
 wire \u_rx_path/u_rx_framer/_104_ ;
 wire \u_rx_path/u_rx_framer/_105_ ;
 wire \u_rx_path/u_rx_framer/_106_ ;
 wire \u_rx_path/u_rx_framer/_107_ ;
 wire \u_rx_path/u_rx_framer/_108_ ;
 wire \u_rx_path/u_rx_framer/_109_ ;
 wire \u_rx_path/u_rx_framer/_110_ ;
 wire \u_rx_path/u_rx_framer/_111_ ;
 wire \u_rx_path/u_rx_framer/_112_ ;
 wire \u_rx_path/u_rx_framer/_113_ ;
 wire \u_rx_path/u_rx_framer/_114_ ;
 wire \u_rx_path/u_rx_framer/_115_ ;
 wire \u_rx_path/u_rx_framer/_116_ ;
 wire \u_rx_path/u_rx_framer/_117_ ;
 wire \u_rx_path/u_rx_framer/_118_ ;
 wire \u_rx_path/u_rx_framer/_119_ ;
 wire \u_rx_path/u_rx_framer/_120_ ;
 wire \u_rx_path/u_rx_framer/_121_ ;
 wire \u_rx_path/u_rx_framer/_122_ ;
 wire \u_rx_path/u_rx_framer/_123_ ;
 wire \u_rx_path/u_rx_framer/_124_ ;
 wire \u_rx_path/u_rx_framer/_125_ ;
 wire \u_rx_path/u_rx_framer/_126_ ;
 wire \u_rx_path/u_rx_framer/_127_ ;
 wire \u_rx_path/u_rx_framer/_128_ ;
 wire net45;
 wire \u_rx_path/u_rx_framer/_130_ ;
 wire \u_rx_path/u_rx_framer/_131_ ;
 wire \u_rx_path/u_rx_framer/_132_ ;
 wire \u_rx_path/u_rx_framer/_133_ ;
 wire clknet_leaf_9_clk_144;
 wire \u_rx_path/u_rx_framer/_135_ ;
 wire \u_rx_path/u_rx_framer/_136_ ;
 wire \u_rx_path/u_rx_framer/_137_ ;
 wire \u_rx_path/u_rx_framer/_138_ ;
 wire \u_rx_path/u_rx_framer/_139_ ;
 wire \u_rx_path/u_rx_framer/_140_ ;
 wire \u_rx_path/u_rx_framer/_141_ ;
 wire \u_rx_path/u_rx_framer/_142_ ;
 wire \u_rx_path/u_rx_framer/_143_ ;
 wire \u_rx_path/u_rx_framer/_144_ ;
 wire \u_rx_path/u_rx_framer/_145_ ;
 wire \u_rx_path/u_rx_framer/_146_ ;
 wire \u_rx_path/u_rx_framer/_147_ ;
 wire \u_rx_path/u_rx_framer/_148_ ;
 wire \u_rx_path/u_rx_framer/_149_ ;
 wire \u_rx_path/u_rx_framer/_150_ ;
 wire \u_rx_path/u_rx_framer/_151_ ;
 wire \u_rx_path/u_rx_framer/_152_ ;
 wire \u_rx_path/u_rx_framer/_153_ ;
 wire \u_rx_path/u_rx_framer/_154_ ;
 wire \u_rx_path/u_rx_framer/_155_ ;
 wire \u_rx_path/u_rx_framer/_156_ ;
 wire \u_rx_path/u_rx_framer/_157_ ;
 wire \u_rx_path/u_rx_framer/_158_ ;
 wire \u_rx_path/u_rx_framer/_159_ ;
 wire \u_rx_path/u_rx_cdc/net23 ;
 wire \u_rx_path/u_rx_framer/_161_ ;
 wire \u_rx_path/u_rx_framer/_162_ ;
 wire clknet_leaf_1_clk_144;
 wire \u_rx_path/net44 ;
 wire \u_rx_path/u_rx_framer/_165_ ;
 wire \u_rx_path/u_rx_framer/_166_ ;
 wire \u_rx_path/u_rx_framer/_167_ ;
 wire \u_rx_path/u_rx_framer/_168_ ;
 wire \u_rx_path/u_rx_framer/_169_ ;
 wire \u_rx_path/u_rx_framer/_170_ ;
 wire \u_rx_path/u_rx_framer/_171_ ;
 wire \u_rx_path/u_rx_framer/_172_ ;
 wire \u_rx_path/u_rx_framer/_173_ ;
 wire \u_rx_path/u_rx_framer/_174_ ;
 wire \u_rx_path/u_rx_framer/_175_ ;
 wire \u_rx_path/u_rx_framer/_176_ ;
 wire \u_rx_path/net40 ;
 wire \u_rx_path/u_rx_framer/_178_ ;
 wire \u_rx_path/u_rx_framer/_179_ ;
 wire \u_rx_path/u_rx_framer/_180_ ;
 wire \u_rx_path/u_rx_framer/_181_ ;
 wire \u_rx_path/u_rx_framer/_182_ ;
 wire \u_rx_path/u_rx_framer/_183_ ;
 wire \u_rx_path/u_rx_framer/_184_ ;
 wire \u_rx_path/u_rx_framer/_185_ ;
 wire \u_rx_path/u_rx_framer/_186_ ;
 wire \u_rx_path/u_rx_framer/_187_ ;
 wire \u_rx_path/u_rx_framer/_188_ ;
 wire \u_rx_path/u_rx_framer/_189_ ;
 wire \u_rx_path/u_rx_framer/_190_ ;
 wire \u_rx_path/u_rx_framer/_191_ ;
 wire clknet_leaf_0_clk_144;
 wire \u_rx_path/u_rx_framer/_193_ ;
 wire \u_rx_path/u_rx_framer/_194_ ;
 wire \u_rx_path/u_rx_framer/_195_ ;
 wire \u_rx_path/u_rx_framer/_196_ ;
 wire \u_rx_path/u_rx_framer/_197_ ;
 wire \u_rx_path/u_rx_framer/_198_ ;
 wire \u_rx_path/u_rx_framer/_199_ ;
 wire \u_rx_path/u_rx_framer/_200_ ;
 wire \u_rx_path/u_rx_framer/_201_ ;
 wire \u_rx_path/u_rx_framer/_202_ ;
 wire \u_rx_path/u_rx_framer/_203_ ;
 wire \u_rx_path/u_rx_framer/_204_ ;
 wire \u_rx_path/u_rx_framer/_205_ ;
 wire \u_rx_path/u_rx_framer/_206_ ;
 wire \u_rx_path/u_rx_framer/_207_ ;
 wire \u_rx_path/u_rx_framer/_208_ ;
 wire \u_rx_path/u_rx_framer/_209_ ;
 wire \u_rx_path/u_rx_framer/_210_ ;
 wire \u_rx_path/u_rx_framer/_211_ ;
 wire \u_rx_path/u_rx_framer/_212_ ;
 wire \u_rx_path/u_rx_framer/_213_ ;
 wire clknet_leaf_3_clk_144;
 wire \u_rx_path/u_rx_framer/_215_ ;
 wire \u_rx_path/u_rx_framer/_216_ ;
 wire \u_rx_path/u_rx_framer/_217_ ;
 wire \u_rx_path/u_rx_framer/_218_ ;
 wire \u_rx_path/u_rx_framer/_219_ ;
 wire \u_rx_path/u_rx_framer/_220_ ;
 wire \u_rx_path/u_rx_framer/_221_ ;
 wire clknet_leaf_2_clk_144;
 wire \u_rx_path/u_rx_framer/_223_ ;
 wire \u_rx_path/u_rx_framer/_224_ ;
 wire \u_rx_path/u_rx_framer/_225_ ;
 wire \u_rx_path/u_rx_framer/_226_ ;
 wire \u_rx_path/u_rx_framer/_227_ ;
 wire \u_rx_path/net42 ;
 wire \u_rx_path/u_rx_framer/_229_ ;
 wire \u_rx_path/u_rx_framer/_230_ ;
 wire \u_rx_path/u_rx_framer/_231_ ;
 wire \u_rx_path/u_rx_framer/_232_ ;
 wire \u_rx_path/u_rx_framer/_233_ ;
 wire \u_rx_path/u_rx_framer/_234_ ;
 wire \u_rx_path/u_rx_framer/_235_ ;
 wire \u_rx_path/u_rx_framer/_236_ ;
 wire \u_rx_path/u_rx_framer/_237_ ;
 wire \u_rx_path/u_rx_framer/_238_ ;
 wire \u_rx_path/u_rx_framer/_239_ ;
 wire \u_rx_path/u_rx_framer/_240_ ;
 wire \u_rx_path/u_rx_framer/_241_ ;
 wire \u_rx_path/u_rx_framer/_242_ ;
 wire \u_rx_path/u_rx_framer/_243_ ;
 wire \u_rx_path/u_rx_framer/_244_ ;
 wire \u_rx_path/u_rx_framer/_245_ ;
 wire \u_rx_path/u_rx_framer/_246_ ;
 wire \u_rx_path/u_rx_framer/_247_ ;
 wire \u_rx_path/u_rx_framer/_248_ ;
 wire \u_rx_path/u_rx_framer/_249_ ;
 wire \u_rx_path/u_rx_framer/_250_ ;
 wire \u_rx_path/u_rx_framer/_251_ ;
 wire \u_rx_path/u_rx_framer/_252_ ;
 wire \u_rx_path/u_rx_framer/_253_ ;
 wire clknet_leaf_8_clk_144;
 wire \u_rx_path/u_rx_framer/_255_ ;
 wire \u_rx_path/u_rx_framer/_256_ ;
 wire \u_rx_path/u_rx_framer/_257_ ;
 wire \u_rx_path/u_rx_framer/_258_ ;
 wire \u_rx_path/u_rx_framer/_259_ ;
 wire \u_rx_path/u_rx_framer/_260_ ;
 wire \u_rx_path/u_rx_framer/_261_ ;
 wire \u_rx_path/u_rx_framer/_262_ ;
 wire \u_rx_path/u_rx_framer/_263_ ;
 wire \u_rx_path/u_rx_framer/_264_ ;
 wire \u_rx_path/u_rx_framer/_265_ ;
 wire \u_rx_path/u_rx_framer/_266_ ;
 wire \u_rx_path/u_rx_framer/_267_ ;
 wire \u_rx_path/u_rx_framer/_268_ ;
 wire \u_rx_path/u_rx_framer/_269_ ;
 wire \u_rx_path/u_rx_framer/_270_ ;
 wire \u_rx_path/u_rx_framer/_271_ ;
 wire \u_rx_path/u_rx_framer/_272_ ;
 wire \u_rx_path/u_rx_framer/_273_ ;
 wire \u_rx_path/u_rx_framer/_274_ ;
 wire \u_rx_path/u_rx_framer/_275_ ;
 wire \u_rx_path/u_rx_framer/_276_ ;
 wire \u_rx_path/u_rx_framer/_277_ ;
 wire \u_rx_path/u_rx_framer/_278_ ;
 wire \u_rx_path/u_rx_framer/_279_ ;
 wire \u_rx_path/u_rx_framer/_280_ ;
 wire \u_rx_path/u_rx_framer/_281_ ;
 wire \u_rx_path/u_rx_framer/_282_ ;
 wire \u_rx_path/u_rx_framer/_283_ ;
 wire \u_rx_path/u_rx_framer/_284_ ;
 wire \u_rx_path/u_rx_framer/_285_ ;
 wire \u_rx_path/u_rx_framer/_286_ ;
 wire \u_rx_path/u_rx_framer/_287_ ;
 wire \u_rx_path/u_rx_framer/_288_ ;
 wire \u_rx_path/u_rx_framer/_289_ ;
 wire \u_rx_path/u_rx_framer/_290_ ;
 wire \u_rx_path/u_rx_framer/_291_ ;
 wire \u_rx_path/u_rx_framer/_292_ ;
 wire \u_rx_path/u_rx_framer/_293_ ;
 wire \u_rx_path/u_rx_framer/_294_ ;
 wire \u_rx_path/u_rx_framer/_295_ ;
 wire \u_rx_path/u_rx_framer/_296_ ;
 wire \u_rx_path/u_rx_framer/_297_ ;
 wire \u_rx_path/u_rx_framer/_298_ ;
 wire \u_rx_path/u_rx_framer/_299_ ;
 wire \u_rx_path/u_rx_framer/_300_ ;
 wire \u_rx_path/u_rx_framer/_301_ ;
 wire \u_rx_path/u_rx_framer/_302_ ;
 wire \u_rx_path/u_rx_framer/_303_ ;
 wire \u_rx_path/u_rx_framer/_304_ ;
 wire \u_rx_path/u_rx_framer/_305_ ;
 wire \u_rx_path/u_rx_framer/_306_ ;
 wire \u_rx_path/u_rx_framer/_307_ ;
 wire \u_rx_path/u_rx_framer/_308_ ;
 wire \u_rx_path/u_rx_framer/_309_ ;
 wire \u_rx_path/u_rx_framer/_310_ ;
 wire \u_rx_path/u_rx_framer/_311_ ;
 wire \u_rx_path/u_rx_framer/_312_ ;
 wire \u_rx_path/u_rx_framer/_313_ ;
 wire \u_rx_path/u_rx_framer/_314_ ;
 wire \u_rx_path/u_rx_framer/_315_ ;
 wire \u_rx_path/u_rx_framer/_316_ ;
 wire \u_rx_path/u_rx_framer/_317_ ;
 wire \u_rx_path/u_rx_framer/_318_ ;
 wire \u_rx_path/u_rx_framer/_319_ ;
 wire \u_rx_path/u_rx_framer/_320_ ;
 wire \u_rx_path/u_rx_framer/_321_ ;
 wire \u_rx_path/u_rx_framer/_322_ ;
 wire \u_rx_path/u_rx_framer/_323_ ;
 wire \u_rx_path/u_rx_framer/_324_ ;
 wire \u_rx_path/u_rx_framer/_325_ ;
 wire \u_rx_path/u_rx_framer/_326_ ;
 wire \u_rx_path/u_rx_framer/_327_ ;
 wire \u_rx_path/u_rx_framer/_328_ ;
 wire \u_rx_path/u_rx_framer/_329_ ;
 wire \u_rx_path/u_rx_framer/_330_ ;
 wire \u_rx_path/u_rx_framer/_331_ ;
 wire \u_rx_path/u_rx_framer/_332_ ;
 wire \u_rx_path/u_rx_framer/_333_ ;
 wire \u_rx_path/u_rx_framer/_334_ ;
 wire \u_rx_path/u_rx_framer/_335_ ;
 wire \u_rx_path/u_rx_framer/_336_ ;
 wire \u_rx_path/u_rx_framer/_337_ ;
 wire \u_rx_path/u_rx_cdc/net32 ;
 wire \u_rx_path/u_rx_framer/_339_ ;
 wire \u_rx_path/u_rx_framer/_340_ ;
 wire \u_rx_path/u_rx_framer/_341_ ;
 wire \u_rx_path/u_rx_framer/_342_ ;
 wire \u_rx_path/u_rx_framer/_343_ ;
 wire \u_rx_path/u_rx_framer/_344_ ;
 wire \u_rx_path/u_rx_framer/_345_ ;
 wire \u_rx_path/u_rx_framer/_346_ ;
 wire \u_rx_path/u_rx_framer/_347_ ;
 wire \u_rx_path/u_rx_framer/_348_ ;
 wire \u_rx_path/u_rx_framer/_349_ ;
 wire \u_rx_path/u_rx_cdc/net35 ;
 wire \u_rx_path/u_rx_framer/_351_ ;
 wire \u_rx_path/u_rx_framer/_352_ ;
 wire \u_rx_path/u_rx_framer/_353_ ;
 wire \u_rx_path/u_rx_framer/_354_ ;
 wire \u_rx_path/u_rx_framer/_355_ ;
 wire \u_rx_path/u_rx_framer/_356_ ;
 wire \u_rx_path/u_rx_framer/_357_ ;
 wire \u_rx_path/u_rx_framer/_358_ ;
 wire \u_rx_path/u_rx_framer/_359_ ;
 wire \u_rx_path/u_rx_framer/_360_ ;
 wire \u_rx_path/u_rx_framer/_361_ ;
 wire \u_rx_path/u_rx_framer/_362_ ;
 wire \u_rx_path/u_rx_framer/_363_ ;
 wire \u_rx_path/u_rx_framer/_364_ ;
 wire \u_rx_path/u_rx_framer/_365_ ;
 wire \u_rx_path/u_rx_framer/_366_ ;
 wire \u_rx_path/u_rx_framer/_367_ ;
 wire \u_rx_path/u_rx_framer/_368_ ;
 wire \u_rx_path/u_rx_framer/_369_ ;
 wire \u_rx_path/u_rx_framer/_370_ ;
 wire \u_rx_path/u_rx_framer/_371_ ;
 wire \u_rx_path/u_rx_framer/_372_ ;
 wire \u_rx_path/u_rx_framer/_373_ ;
 wire \u_rx_path/u_rx_framer/_374_ ;
 wire \u_rx_path/u_rx_framer/_375_ ;
 wire \u_rx_path/u_rx_framer/_376_ ;
 wire \u_rx_path/u_rx_framer/_377_ ;
 wire \u_rx_path/u_rx_framer/_378_ ;
 wire \u_rx_path/u_rx_framer/_379_ ;
 wire \u_rx_path/u_rx_framer/_380_ ;
 wire \u_rx_path/u_rx_framer/_381_ ;
 wire \u_rx_path/u_rx_framer/_382_ ;
 wire \u_rx_path/u_rx_framer/_383_ ;
 wire \u_rx_path/u_rx_framer/_384_ ;
 wire \u_rx_path/u_rx_framer/_385_ ;
 wire \u_rx_path/u_rx_framer/_386_ ;
 wire \u_rx_path/u_rx_framer/_387_ ;
 wire \u_rx_path/u_rx_framer/_388_ ;
 wire \u_rx_path/u_rx_framer/_389_ ;
 wire \u_rx_path/u_rx_framer/_390_ ;
 wire \u_rx_path/u_rx_framer/_391_ ;
 wire \u_rx_path/u_rx_framer/_392_ ;
 wire \u_rx_path/u_rx_framer/_393_ ;
 wire \u_rx_path/u_rx_framer/_394_ ;
 wire \u_rx_path/u_rx_framer/_395_ ;
 wire \u_rx_path/u_rx_framer/_396_ ;
 wire \u_rx_path/u_rx_framer/_397_ ;
 wire \u_rx_path/u_rx_framer/_398_ ;
 wire \u_rx_path/u_rx_framer/_399_ ;
 wire \u_rx_path/u_rx_framer/_400_ ;
 wire \u_rx_path/u_rx_framer/_401_ ;
 wire \u_rx_path/u_rx_framer/_402_ ;
 wire \u_rx_path/u_rx_framer/_403_ ;
 wire \u_rx_path/u_rx_framer/_404_ ;
 wire \u_rx_path/u_rx_framer/_405_ ;
 wire \u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_edge_seen ;
 wire \u_rx_path/u_rx_framer/sync_hold ;
 wire \u_tx_serializer/_01_ ;
 wire \u_tx_serializer/_02_ ;
 wire \u_tx_serializer/_03_ ;
 wire \u_tx_serializer/_04_ ;
 wire \u_tx_serializer/bit_stb ;
 wire \u_tx_serializer/nrzi_bit_in ;
 wire \u_tx_serializer/nrzi_bit_stb ;
 wire \u_tx_serializer/nrzi_bypass ;
 wire \u_tx_serializer/nrzi_level ;
 wire \u_tx_serializer/nrzi_sof ;
 wire \u_tx_serializer/stuff_bit_in ;
 wire \u_tx_serializer/stuff_bit_out ;
 wire \u_tx_serializer/stuff_bit_stb ;
 wire \u_tx_serializer/stuff_bypass ;
 wire \u_tx_serializer/stuff_consume ;
 wire \u_tx_serializer/stuff_pending_after ;
 wire \u_tx_serializer/stuff_sof ;
 wire \u_tx_serializer/u_framer/_000_ ;
 wire \u_tx_serializer/u_framer/_001_ ;
 wire \u_tx_serializer/u_framer/_002_ ;
 wire \u_tx_serializer/u_framer/_003_ ;
 wire \u_tx_serializer/u_framer/_004_ ;
 wire \u_tx_serializer/u_framer/_005_ ;
 wire \u_tx_serializer/u_framer/_006_ ;
 wire \u_tx_serializer/u_framer/_007_ ;
 wire \u_tx_serializer/u_framer/_008_ ;
 wire \u_tx_serializer/u_framer/_009_ ;
 wire \u_tx_serializer/u_framer/_010_ ;
 wire \u_tx_serializer/u_framer/_011_ ;
 wire \u_tx_serializer/u_framer/_012_ ;
 wire \u_tx_serializer/u_framer/_013_ ;
 wire \u_tx_serializer/u_framer/_014_ ;
 wire \u_tx_serializer/u_framer/_015_ ;
 wire \u_tx_serializer/u_framer/_016_ ;
 wire \u_tx_serializer/u_framer/_017_ ;
 wire \u_tx_serializer/u_framer/_018_ ;
 wire \u_tx_serializer/u_framer/_019_ ;
 wire \u_tx_serializer/u_framer/_020_ ;
 wire \u_tx_serializer/u_framer/_021_ ;
 wire \u_tx_serializer/u_framer/_022_ ;
 wire \u_tx_serializer/u_framer/_023_ ;
 wire \u_tx_serializer/u_framer/_024_ ;
 wire \u_tx_serializer/u_framer/_025_ ;
 wire \u_tx_serializer/u_framer/_026_ ;
 wire \u_tx_serializer/u_framer/_027_ ;
 wire \u_tx_serializer/u_framer/_028_ ;
 wire \u_tx_serializer/u_framer/_029_ ;
 wire \u_tx_serializer/u_framer/_030_ ;
 wire \u_tx_serializer/u_framer/_031_ ;
 wire \u_tx_serializer/u_framer/_032_ ;
 wire \u_tx_serializer/u_framer/_033_ ;
 wire \u_tx_serializer/u_framer/_034_ ;
 wire \u_tx_serializer/u_framer/_035_ ;
 wire \u_tx_serializer/u_framer/_036_ ;
 wire \u_tx_serializer/u_framer/_037_ ;
 wire \u_rx_path/u_rx_cdc/net34 ;
 wire \u_tx_serializer/u_framer/_039_ ;
 wire \u_rx_path/u_rx_framer/net31 ;
 wire \u_tx_serializer/u_framer/net33 ;
 wire \u_tx_serializer/u_framer/_042_ ;
 wire \u_rx_path/u_rx_cdc/net39 ;
 wire \u_tx_serializer/u_framer/_044_ ;
 wire \u_tx_serializer/u_framer/_045_ ;
 wire \u_tx_serializer/u_framer/_046_ ;
 wire \u_tx_serializer/u_framer/_047_ ;
 wire \u_tx_serializer/u_framer/_048_ ;
 wire \u_tx_serializer/u_framer/_049_ ;
 wire \u_tx_serializer/u_framer/_050_ ;
 wire \u_tx_serializer/u_framer/_051_ ;
 wire \u_tx_serializer/u_framer/_052_ ;
 wire \u_tx_serializer/u_framer/_053_ ;
 wire \u_tx_serializer/u_framer/_054_ ;
 wire \u_tx_serializer/u_framer/_055_ ;
 wire \u_tx_serializer/u_framer/_056_ ;
 wire \u_tx_serializer/u_framer/_057_ ;
 wire \u_tx_serializer/u_framer/_058_ ;
 wire \u_tx_serializer/u_framer/_059_ ;
 wire \u_tx_serializer/u_framer/_060_ ;
 wire \u_tx_serializer/u_framer/_061_ ;
 wire \u_tx_serializer/u_framer/first_byte ;
 wire \u_tx_serializer/u_nrzi/_0_ ;
 wire \u_tx_serializer/u_nrzi/_1_ ;
 wire \u_tx_serializer/u_nrzi/_2_ ;
 wire \u_tx_serializer/u_nrzi/_3_ ;
 wire \u_tx_serializer/u_stuffer/_00_ ;
 wire \u_tx_serializer/u_stuffer/_01_ ;
 wire \u_tx_serializer/u_stuffer/_02_ ;
 wire \u_tx_serializer/u_stuffer/_03_ ;
 wire \u_tx_serializer/u_stuffer/_04_ ;
 wire \u_tx_serializer/u_stuffer/_05_ ;
 wire \u_tx_serializer/u_stuffer/_06_ ;
 wire \u_tx_serializer/u_stuffer/_07_ ;
 wire \u_tx_serializer/u_stuffer/_08_ ;
 wire \u_tx_serializer/u_stuffer/_09_ ;
 wire \u_tx_serializer/u_stuffer/_10_ ;
 wire \u_tx_serializer/u_stuffer/_11_ ;
 wire \u_tx_serializer/u_stuffer/_12_ ;
 wire \u_tx_serializer/u_stuffer/_13_ ;
 wire \u_tx_serializer/u_stuffer/_14_ ;
 wire \u_tx_serializer/u_stuffer/_15_ ;
 wire clknet_leaf_7_clk_144;
 wire \u_rx_path/net43 ;
 wire \u_rx_path/u_rx_cdc/net28 ;
 wire \u_rx_path/u_rx_cdc/net29 ;
 wire \u_rx_path/u_rx_framer/net30 ;
 wire \u_rx_path/u_rx_cdc/net26 ;
 wire \u_rx_path/u_rx_framer/net22 ;
 wire clknet_leaf_10_clk_144;
 wire clknet_leaf_11_clk_144;
 wire clknet_leaf_12_clk_144;
 wire clknet_leaf_13_clk_144;
 wire clknet_leaf_14_clk_144;
 wire clknet_leaf_15_clk_144;
 wire clknet_leaf_16_clk_144;
 wire clknet_leaf_17_clk_144;
 wire clknet_leaf_18_clk_144;
 wire clknet_leaf_19_clk_144;
 wire clknet_leaf_20_clk_144;
 wire clknet_leaf_21_clk_144;
 wire clknet_leaf_22_clk_144;
 wire clknet_leaf_23_clk_144;
 wire clknet_leaf_24_clk_144;
 wire clknet_leaf_25_clk_144;
 wire clknet_leaf_26_clk_144;
 wire clknet_leaf_27_clk_144;
 wire clknet_leaf_28_clk_144;
 wire clknet_leaf_29_clk_144;
 wire clknet_leaf_30_clk_144;
 wire clknet_leaf_31_clk_144;
 wire clknet_leaf_32_clk_144;
 wire clknet_leaf_33_clk_144;
 wire clknet_leaf_34_clk_144;
 wire clknet_leaf_35_clk_144;
 wire clknet_leaf_36_clk_144;
 wire clknet_leaf_37_clk_144;
 wire clknet_leaf_38_clk_144;
 wire clknet_leaf_39_clk_144;
 wire clknet_0_clk_144;
 wire clknet_2_0__leaf_clk_144;
 wire clknet_2_1__leaf_clk_144;
 wire clknet_2_2__leaf_clk_144;
 wire clknet_2_3__leaf_clk_144;
 wire clknet_0_clk_utmi;
 wire clknet_2_0__leaf_clk_utmi;
 wire clknet_2_1__leaf_clk_utmi;
 wire clknet_2_2__leaf_clk_utmi;
 wire clknet_2_3__leaf_clk_utmi;
 wire [7:0] dataout_s1;
 wire [7:0] dataout_s2;
 wire [1:0] opmode_s1;
 wire [1:0] opmode_s2;
 wire [0:0] rst144_meta;
 wire [0:0] rstutmi_meta;
 wire [7:0] \u_rx_path/rx_byte_144 ;
 wire [2:0] \u_rx_path/u_bit_destuffer/ones_run ;
 wire [3:0] \u_rx_path/u_bit_sync/_01_ ;
 wire [3:0] \u_rx_path/u_bit_sync/phase ;
 wire [1:0] \u_rx_path/u_rx_cdc/linestate_s1 ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[0] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[1] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[2] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[3] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[4] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[5] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[6] ;
 wire [7:0] \u_rx_path/u_rx_cdc/mem[7] ;
 wire [3:0] \u_rx_path/u_rx_cdc/rptr_bin ;
 wire [3:0] \u_rx_path/u_rx_cdc/rptr_bin_next ;
 wire [2:0] \u_rx_path/u_rx_cdc/rptr_gray ;
 wire [2:0] \u_rx_path/u_rx_cdc/rptr_gray_next ;
 wire [3:0] \u_rx_path/u_rx_cdc/rptr_gray_ws1 ;
 wire [3:0] \u_rx_path/u_rx_cdc/rptr_gray_ws2 ;
 wire [0:0] \u_rx_path/u_rx_cdc/rst144_meta ;
 wire [0:0] \u_rx_path/u_rx_cdc/rstutmi_meta ;
 wire [2:0] \u_rx_path/u_rx_cdc/wptr_bin ;
 wire [3:0] \u_rx_path/u_rx_cdc/wptr_bin_next ;
 wire [3:0] \u_rx_path/u_rx_cdc/wptr_gray ;
 wire [2:0] \u_rx_path/u_rx_cdc/wptr_gray_next ;
 wire [3:0] \u_rx_path/u_rx_cdc/wptr_gray_rs1 ;
 wire [3:0] \u_rx_path/u_rx_cdc/wptr_gray_rs2 ;
 wire [31:0] \u_rx_path/u_rx_framer/active_cycles ;
 wire [2:0] \u_rx_path/u_rx_framer/bit_count ;
 wire [7:0] \u_rx_path/u_rx_framer/byte_shreg ;
 wire [4:0] \u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age ;
 wire [4:0] \u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles ;
 wire [4:0] \u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since ;
 wire [19:0] \u_rx_path/u_rx_framer/j_run ;
 wire [19:0] \u_rx_path/u_rx_framer/se0_run ;
 wire [6:0] \u_rx_path/u_rx_framer/sync_shreg ;
 wire [3:0] \u_tx_serializer/_00_ ;
 wire [3:0] \u_tx_serializer/div_cnt ;
 wire [2:0] \u_tx_serializer/u_framer/bit_idx ;
 wire [7:0] \u_tx_serializer/u_framer/byte_reg ;
 wire [7:0] \u_tx_serializer/u_framer/state ;
 wire [2:0] \u_tx_serializer/u_stuffer/run ;

 sky130_fd_sc_hd__nand2b_1 _09_ (.A_N(opmode_s2[1]),
    .B(opmode_s2[0]),
    .Y(_05_));
 sky130_fd_sc_hd__and3_1 _10_ (.A(suspendm_s2),
    .B(ser_tx_drive_en),
    .C(_05_),
    .X(tx_oe));
 sky130_fd_sc_hd__and3_1 _11_ (.A(suspendm_s2),
    .B(ser_tx_drive_en),
    .C(_05_),
    .X(tx_drive_en));
 sky130_fd_sc_hd__xor2_1 _12_ (.A(accept_tog_s2),
    .B(accept_tog_s3),
    .X(TxReady));
 sky130_fd_sc_hd__inv_1 _13_ (.A(Reset),
    .Y(_00_));
 sky130_fd_sc_hd__inv_1 _14_ (.A(Reset),
    .Y(_01_));
 sky130_fd_sc_hd__inv_1 _15_ (.A(Reset),
    .Y(_02_));
 sky130_fd_sc_hd__nand3b_1 _16_ (.A_N(ser_txready),
    .B(txready_144_q),
    .C(txvalid_144_q),
    .Y(_06_));
 sky130_fd_sc_hd__xnor2_1 _17_ (.A(accept_toggle_144),
    .B(_06_),
    .Y(_04_));
 sky130_fd_sc_hd__inv_1 _18_ (.A(Reset),
    .Y(_03_));
 sky130_fd_sc_hd__dfrtp_1 _19_ (.CLK(clknet_leaf_23_clk_144),
    .D(_04_),
    .RESET_B(rst_144_n),
    .Q(accept_toggle_144));
 sky130_fd_sc_hd__dfrtp_1 _20_ (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(accept_toggle_144),
    .RESET_B(net46),
    .Q(accept_tog_s1));
 sky130_fd_sc_hd__dfrtp_1 _21_ (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(accept_tog_s1),
    .RESET_B(net46),
    .Q(accept_tog_s2));
 sky130_fd_sc_hd__dfrtp_1 _22_ (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(accept_tog_s2),
    .RESET_B(net46),
    .Q(accept_tog_s3));
 sky130_fd_sc_hd__dfrtp_1 _23_ (.CLK(clknet_leaf_23_clk_144),
    .D(ser_txready),
    .RESET_B(rst_144_n),
    .Q(txready_144_q));
 sky130_fd_sc_hd__dfrtp_1 _24_ (.CLK(clknet_leaf_23_clk_144),
    .D(txvalid_s3),
    .RESET_B(rst_144_n),
    .Q(txvalid_144_q));
 sky130_fd_sc_hd__dfrtp_1 _25_ (.CLK(clknet_leaf_15_clk_144),
    .D(TxValid),
    .RESET_B(net45),
    .Q(txvalid_s1));
 sky130_fd_sc_hd__dfrtp_1 _26_ (.CLK(clknet_leaf_15_clk_144),
    .D(txvalid_s1),
    .RESET_B(net45),
    .Q(txvalid_s2));
 sky130_fd_sc_hd__dfrtp_1 _27_ (.CLK(clknet_leaf_14_clk_144),
    .D(txvalid_s2),
    .RESET_B(net45),
    .Q(txvalid_s3));
 sky130_fd_sc_hd__dfrtp_1 _28_ (.CLK(clknet_leaf_11_clk_144),
    .D(DataOut[0]),
    .RESET_B(net45),
    .Q(dataout_s1[0]));
 sky130_fd_sc_hd__dfrtp_1 _29_ (.CLK(clknet_leaf_19_clk_144),
    .D(DataOut[1]),
    .RESET_B(net45),
    .Q(dataout_s1[1]));
 sky130_fd_sc_hd__dfrtp_1 _30_ (.CLK(clknet_leaf_11_clk_144),
    .D(DataOut[2]),
    .RESET_B(net45),
    .Q(dataout_s1[2]));
 sky130_fd_sc_hd__dfrtp_1 _31_ (.CLK(clknet_leaf_15_clk_144),
    .D(DataOut[3]),
    .RESET_B(net45),
    .Q(dataout_s1[3]));
 sky130_fd_sc_hd__dfrtp_1 _32_ (.CLK(clknet_leaf_17_clk_144),
    .D(DataOut[4]),
    .RESET_B(net45),
    .Q(dataout_s1[4]));
 sky130_fd_sc_hd__dfrtp_1 _33_ (.CLK(clknet_leaf_17_clk_144),
    .D(DataOut[5]),
    .RESET_B(net45),
    .Q(dataout_s1[5]));
 sky130_fd_sc_hd__dfrtp_1 _34_ (.CLK(clknet_leaf_16_clk_144),
    .D(DataOut[6]),
    .RESET_B(net45),
    .Q(dataout_s1[6]));
 sky130_fd_sc_hd__dfrtp_1 _35_ (.CLK(clknet_leaf_16_clk_144),
    .D(DataOut[7]),
    .RESET_B(net45),
    .Q(dataout_s1[7]));
 sky130_fd_sc_hd__dfrtp_1 _36_ (.CLK(clknet_leaf_16_clk_144),
    .D(dataout_s1[0]),
    .RESET_B(net45),
    .Q(dataout_s2[0]));
 sky130_fd_sc_hd__dfrtp_1 _37_ (.CLK(clknet_leaf_19_clk_144),
    .D(dataout_s1[1]),
    .RESET_B(net45),
    .Q(dataout_s2[1]));
 sky130_fd_sc_hd__dfrtp_1 _38_ (.CLK(clknet_leaf_15_clk_144),
    .D(dataout_s1[2]),
    .RESET_B(net45),
    .Q(dataout_s2[2]));
 sky130_fd_sc_hd__dfrtp_1 _39_ (.CLK(clknet_leaf_15_clk_144),
    .D(dataout_s1[3]),
    .RESET_B(net45),
    .Q(dataout_s2[3]));
 sky130_fd_sc_hd__dfrtp_1 _40_ (.CLK(clknet_leaf_17_clk_144),
    .D(dataout_s1[4]),
    .RESET_B(net45),
    .Q(dataout_s2[4]));
 sky130_fd_sc_hd__dfrtp_1 _41_ (.CLK(clknet_leaf_19_clk_144),
    .D(dataout_s1[5]),
    .RESET_B(net45),
    .Q(dataout_s2[5]));
 sky130_fd_sc_hd__dfrtp_1 _42_ (.CLK(clknet_leaf_17_clk_144),
    .D(dataout_s1[6]),
    .RESET_B(net45),
    .Q(dataout_s2[6]));
 sky130_fd_sc_hd__dfrtp_1 _43_ (.CLK(clknet_leaf_16_clk_144),
    .D(dataout_s1[7]),
    .RESET_B(net45),
    .Q(dataout_s2[7]));
 sky130_fd_sc_hd__dfrtp_1 _44_ (.CLK(clknet_leaf_17_clk_144),
    .D(OpMode[0]),
    .RESET_B(net45),
    .Q(opmode_s1[0]));
 sky130_fd_sc_hd__dfrtp_1 _45_ (.CLK(clknet_leaf_16_clk_144),
    .D(OpMode[1]),
    .RESET_B(net45),
    .Q(opmode_s1[1]));
 sky130_fd_sc_hd__dfrtp_1 _46_ (.CLK(clknet_leaf_17_clk_144),
    .D(opmode_s1[0]),
    .RESET_B(net45),
    .Q(opmode_s2[0]));
 sky130_fd_sc_hd__dfrtp_1 _47_ (.CLK(clknet_leaf_16_clk_144),
    .D(opmode_s1[1]),
    .RESET_B(net45),
    .Q(opmode_s2[1]));
 sky130_fd_sc_hd__dfrtp_1 _48_ (.CLK(clknet_leaf_11_clk_144),
    .D(TermSelect),
    .RESET_B(net45),
    .Q(termsel_s1));
 sky130_fd_sc_hd__dfrtp_1 _49_ (.CLK(clknet_leaf_11_clk_144),
    .D(termsel_s1),
    .RESET_B(net45),
    .Q(termsel_s2));
 sky130_fd_sc_hd__dfstp_2 _50_ (.CLK(clknet_leaf_11_clk_144),
    .D(SuspendM),
    .SET_B(net45),
    .Q(suspendm_s1));
 sky130_fd_sc_hd__dfstp_2 _51_ (.CLK(clknet_leaf_16_clk_144),
    .D(suspendm_s1),
    .SET_B(net45),
    .Q(suspendm_s2));
 sky130_fd_sc_hd__dfrtp_1 _52_ (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(_08_),
    .RESET_B(_00_),
    .Q(rstutmi_meta[0]));
 sky130_fd_sc_hd__dfrtp_1 _53_ (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(rstutmi_meta[0]),
    .RESET_B(_03_),
    .Q(rst_utmi_n));
 sky130_fd_sc_hd__dfrtp_1 _54_ (.CLK(clknet_leaf_14_clk_144),
    .D(_07_),
    .RESET_B(_01_),
    .Q(rst144_meta[0]));
 sky130_fd_sc_hd__dfrtp_4 _55_ (.CLK(clknet_leaf_23_clk_144),
    .D(rst144_meta[0]),
    .RESET_B(_02_),
    .Q(rst_144_n));
 sky130_fd_sc_hd__conb_1 _56_ (.HI(_07_));
 sky130_fd_sc_hd__conb_1 _57_ (.HI(_08_));
 sky130_fd_sc_hd__buf_4 clkbuf_0_clk_144 (.A(clk_144),
    .X(clknet_0_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_0_clk_utmi (.A(clk_utmi),
    .X(clknet_0_clk_utmi));
 sky130_fd_sc_hd__buf_4 clkbuf_2_0__f_clk_144 (.A(clknet_0_clk_144),
    .X(clknet_2_0__leaf_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_2_0__f_clk_utmi (.A(clknet_0_clk_utmi),
    .X(clknet_2_0__leaf_clk_utmi));
 sky130_fd_sc_hd__buf_4 clkbuf_2_1__f_clk_144 (.A(clknet_0_clk_144),
    .X(clknet_2_1__leaf_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_2_1__f_clk_utmi (.A(clknet_0_clk_utmi),
    .X(clknet_2_1__leaf_clk_utmi));
 sky130_fd_sc_hd__buf_4 clkbuf_2_2__f_clk_144 (.A(clknet_0_clk_144),
    .X(clknet_2_2__leaf_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_2_2__f_clk_utmi (.A(clknet_0_clk_utmi),
    .X(clknet_2_2__leaf_clk_utmi));
 sky130_fd_sc_hd__buf_4 clkbuf_2_3__f_clk_144 (.A(clknet_0_clk_144),
    .X(clknet_2_3__leaf_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_2_3__f_clk_utmi (.A(clknet_0_clk_utmi),
    .X(clknet_2_3__leaf_clk_utmi));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_0_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_0_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_10_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_10_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_11_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_11_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_12_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_12_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_13_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_13_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_14_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_14_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_15_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_15_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_16_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_16_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_17_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_17_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_18_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_18_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_19_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_19_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_1_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_1_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_20_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_20_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_21_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_21_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_22_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_22_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_23_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_23_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_24_clk_144 (.A(clknet_2_3__leaf_clk_144),
    .X(clknet_leaf_24_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_25_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_25_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_26_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_26_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_27_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_27_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_28_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_28_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_29_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_29_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_2_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_2_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_30_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_30_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_31_clk_144 (.A(clknet_2_1__leaf_clk_144),
    .X(clknet_leaf_31_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_32_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_32_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_33_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_33_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_34_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_34_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_35_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_35_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_36_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_36_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_37_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_37_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_38_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_38_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_39_clk_144 (.A(clknet_2_0__leaf_clk_144),
    .X(clknet_leaf_39_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_3_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_3_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_4_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_4_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_5_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_5_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_6_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_6_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_7_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_7_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_8_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_8_clk_144));
 sky130_fd_sc_hd__buf_4 clkbuf_leaf_9_clk_144 (.A(clknet_2_2__leaf_clk_144),
    .X(clknet_leaf_9_clk_144));
 sky130_fd_sc_hd__bufinv_16 clkload0 (.A(clknet_2_0__leaf_clk_144));
 sky130_fd_sc_hd__inv_6 clkload1 (.A(clknet_2_1__leaf_clk_144));
 sky130_fd_sc_hd__inv_1 clkload10 (.A(clknet_leaf_25_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload11 (.A(clknet_leaf_26_clk_144));
 sky130_fd_sc_hd__inv_1 clkload12 (.A(clknet_leaf_27_clk_144));
 sky130_fd_sc_hd__clkinv_2 clkload13 (.A(clknet_leaf_28_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload14 (.A(clknet_leaf_29_clk_144));
 sky130_fd_sc_hd__inv_1 clkload15 (.A(clknet_leaf_31_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload16 (.A(clknet_leaf_1_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload17 (.A(clknet_leaf_2_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload18 (.A(clknet_leaf_3_clk_144));
 sky130_fd_sc_hd__inv_1 clkload19 (.A(clknet_leaf_4_clk_144));
 sky130_fd_sc_hd__inv_1 clkload2 (.A(clknet_leaf_0_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload20 (.A(clknet_leaf_5_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload21 (.A(clknet_leaf_8_clk_144));
 sky130_fd_sc_hd__inv_1 clkload22 (.A(clknet_leaf_9_clk_144));
 sky130_fd_sc_hd__inv_1 clkload23 (.A(clknet_leaf_10_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload24 (.A(clknet_leaf_11_clk_144));
 sky130_fd_sc_hd__clkinv_2 clkload25 (.A(clknet_leaf_12_clk_144));
 sky130_fd_sc_hd__inv_1 clkload26 (.A(clknet_leaf_13_clk_144));
 sky130_fd_sc_hd__inv_1 clkload27 (.A(clknet_leaf_14_clk_144));
 sky130_fd_sc_hd__inv_1 clkload28 (.A(clknet_leaf_16_clk_144));
 sky130_fd_sc_hd__inv_1 clkload29 (.A(clknet_leaf_17_clk_144));
 sky130_fd_sc_hd__inv_1 clkload3 (.A(clknet_leaf_33_clk_144));
 sky130_fd_sc_hd__inv_1 clkload30 (.A(clknet_leaf_18_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload31 (.A(clknet_leaf_19_clk_144));
 sky130_fd_sc_hd__clkinv_2 clkload32 (.A(clknet_leaf_20_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload33 (.A(clknet_leaf_21_clk_144));
 sky130_fd_sc_hd__inv_1 clkload34 (.A(clknet_leaf_22_clk_144));
 sky130_fd_sc_hd__inv_1 clkload35 (.A(clknet_leaf_23_clk_144));
 sky130_fd_sc_hd__inv_1 clkload36 (.A(clknet_leaf_24_clk_144));
 sky130_fd_sc_hd__clkinv_4 clkload37 (.A(clknet_2_2__leaf_clk_utmi));
 sky130_fd_sc_hd__clkinv_2 clkload38 (.A(clknet_2_3__leaf_clk_utmi));
 sky130_fd_sc_hd__inv_1 clkload4 (.A(clknet_leaf_34_clk_144));
 sky130_fd_sc_hd__clkinv_1 clkload5 (.A(clknet_leaf_35_clk_144));
 sky130_fd_sc_hd__inv_1 clkload6 (.A(clknet_leaf_36_clk_144));
 sky130_fd_sc_hd__inv_1 clkload7 (.A(clknet_leaf_37_clk_144));
 sky130_fd_sc_hd__inv_1 clkload8 (.A(clknet_leaf_38_clk_144));
 sky130_fd_sc_hd__clkinv_2 clkload9 (.A(clknet_leaf_39_clk_144));
 sky130_fd_sc_hd__dlygate4sd3_1 hold46 (.A(rst_utmi_n),
    .X(net46));
 sky130_fd_sc_hd__buf_4 place45 (.A(rst_144_n),
    .X(net45));
 sky130_fd_sc_hd__buf_4 \u_rx_path/place40  (.A(\u_rx_path/rxd_edge ),
    .X(\u_rx_path/net40 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/place41  (.A(\u_rx_path/rx_active_144 ),
    .X(\u_rx_path/net41 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/place42  (.A(\u_rx_path/rst_144_n ),
    .X(\u_rx_path/net42 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/place43  (.A(\u_rx_path/rst_144_n ),
    .X(\u_rx_path/net43 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/place44  (.A(\u_rx_path/rst_144_n ),
    .X(\u_rx_path/net44 ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_bit_destuffer/_18_  (.A(\u_rx_path/net41 ),
    .Y(\u_rx_path/u_bit_destuffer/_06_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_bit_destuffer/_19_  (.A(\u_rx_path/u_bit_destuffer/ones_run [2]),
    .B(\u_rx_path/u_bit_destuffer/ones_run [1]),
    .Y(\u_rx_path/u_bit_destuffer/_07_ ));
 sky130_fd_sc_hd__o31ai_1 \u_rx_path/u_bit_destuffer/_20_  (.A1(\u_rx_path/u_bit_destuffer/ones_run [0]),
    .A2(\u_rx_path/u_bit_destuffer/_06_ ),
    .A3(\u_rx_path/u_bit_destuffer/_07_ ),
    .B1(\u_rx_path/data_strobe ),
    .Y(\u_rx_path/u_bit_destuffer/_08_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_bit_destuffer/_21_  (.A(\u_rx_path/u_bit_destuffer/_08_ ),
    .Y(\u_rx_path/u_bit_destuffer/_00_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_bit_destuffer/_22_  (.A(\u_rx_path/u_bit_destuffer/ones_run [0]),
    .B(\u_rx_path/u_bit_destuffer/_07_ ),
    .Y(\u_rx_path/u_bit_destuffer/_09_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_bit_destuffer/_23_  (.A(\u_rx_path/data_bit ),
    .B(\u_rx_path/net41 ),
    .C(\u_rx_path/data_strobe ),
    .D(\u_rx_path/u_bit_destuffer/_09_ ),
    .X(\u_rx_path/u_bit_destuffer/_01_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_bit_destuffer/_24_  (.A_N(\u_rx_path/data_strobe ),
    .B(\u_rx_path/net41 ),
    .Y(\u_rx_path/u_bit_destuffer/_10_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_bit_destuffer/_25_  (.A(\u_rx_path/u_bit_destuffer/ones_run [0]),
    .B(\u_rx_path/u_bit_destuffer/ones_run [1]),
    .C(\u_rx_path/u_bit_destuffer/_10_ ),
    .X(\u_rx_path/u_bit_destuffer/_11_ ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_bit_destuffer/_26_  (.A(\u_rx_path/data_strobe ),
    .B_N(\u_rx_path/net41 ),
    .Y(\u_rx_path/u_bit_destuffer/_12_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_bit_destuffer/_27_  (.A1(\u_rx_path/data_bit ),
    .A2(\u_rx_path/net41 ),
    .A3(\u_rx_path/u_bit_destuffer/_07_ ),
    .B1(\u_rx_path/u_bit_destuffer/_12_ ),
    .Y(\u_rx_path/u_bit_destuffer/_13_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_bit_destuffer/_28_  (.A1(\u_rx_path/u_bit_destuffer/ones_run [0]),
    .A2(\u_rx_path/u_bit_destuffer/_10_ ),
    .B1(\u_rx_path/u_bit_destuffer/ones_run [1]),
    .Y(\u_rx_path/u_bit_destuffer/_14_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_bit_destuffer/_29_  (.A(\u_rx_path/u_bit_destuffer/_11_ ),
    .B(\u_rx_path/u_bit_destuffer/_13_ ),
    .C(\u_rx_path/u_bit_destuffer/_14_ ),
    .Y(\u_rx_path/u_bit_destuffer/_02_ ));
 sky130_fd_sc_hd__mux2_2 \u_rx_path/u_bit_destuffer/_30_  (.A0(\u_rx_path/data_bit ),
    .A1(\u_rx_path/out_bit ),
    .S(\u_rx_path/u_bit_destuffer/_08_ ),
    .X(\u_rx_path/u_bit_destuffer/_03_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_bit_destuffer/_31_  (.A1(\u_rx_path/u_bit_destuffer/ones_run [0]),
    .A2(\u_rx_path/u_bit_destuffer/ones_run [1]),
    .A3(\u_rx_path/u_bit_destuffer/_10_ ),
    .B1(\u_rx_path/u_bit_destuffer/ones_run [2]),
    .Y(\u_rx_path/u_bit_destuffer/_15_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_bit_destuffer/_32_  (.A(\u_rx_path/u_bit_destuffer/_13_ ),
    .B(\u_rx_path/u_bit_destuffer/_15_ ),
    .Y(\u_rx_path/u_bit_destuffer/_04_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_bit_destuffer/_33_  (.A(\u_rx_path/u_bit_destuffer/ones_run [0]),
    .Y(\u_rx_path/u_bit_destuffer/_16_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_bit_destuffer/_34_  (.A1(\u_rx_path/u_bit_destuffer/_16_ ),
    .A2(\u_rx_path/data_strobe ),
    .B1(\u_rx_path/net41 ),
    .Y(\u_rx_path/u_bit_destuffer/_17_ ));
 sky130_fd_sc_hd__a41o_1 \u_rx_path/u_bit_destuffer/_35_  (.A1(\u_rx_path/data_bit ),
    .A2(\u_rx_path/u_bit_destuffer/_16_ ),
    .A3(\u_rx_path/data_strobe ),
    .A4(\u_rx_path/u_bit_destuffer/_07_ ),
    .B1(\u_rx_path/u_bit_destuffer/_17_ ),
    .X(\u_rx_path/u_bit_destuffer/_05_ ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_destuffer/_36_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_bit_destuffer/_03_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/out_bit ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_destuffer/_37_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_bit_destuffer/_05_ ),
    .SET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_bit_destuffer/ones_run [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_destuffer/_38_  (.CLK(clknet_leaf_26_clk_144),
    .D(\u_rx_path/u_bit_destuffer/_02_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_bit_destuffer/ones_run [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_destuffer/_39_  (.CLK(clknet_leaf_26_clk_144),
    .D(\u_rx_path/u_bit_destuffer/_04_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_bit_destuffer/ones_run [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_destuffer/_40_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_bit_destuffer/_00_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/bit_valid ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_destuffer/_41_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_rx_path/u_bit_destuffer/_01_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/stuff_err ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_bit_sync/_08_  (.A(\u_rx_path/u_bit_sync/rxd_ff2 ),
    .B(\u_rx_path/bit_level ),
    .X(\u_rx_path/rxd_edge ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_bit_sync/_09_  (.A_N(\u_rx_path/net40 ),
    .B(\u_rx_path/u_bit_sync/phase [0]),
    .Y(\u_rx_path/u_bit_sync/_01_ [0]));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_bit_sync/_10_  (.A(\u_rx_path/u_bit_sync/phase [0]),
    .B(\u_rx_path/u_bit_sync/phase [1]),
    .Y(\u_rx_path/u_bit_sync/_02_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_bit_sync/_11_  (.A(\u_rx_path/net40 ),
    .B(\u_rx_path/u_bit_sync/_02_ ),
    .Y(\u_rx_path/u_bit_sync/_01_ [1]));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_bit_sync/_12_  (.A_N(\u_rx_path/u_bit_sync/phase [3]),
    .B(\u_rx_path/u_bit_sync/phase [2]),
    .Y(\u_rx_path/u_bit_sync/_03_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_bit_sync/_13_  (.A1(\u_rx_path/u_bit_sync/phase [0]),
    .A2(\u_rx_path/u_bit_sync/phase [1]),
    .B1(\u_rx_path/u_bit_sync/phase [3]),
    .Y(\u_rx_path/u_bit_sync/_04_ ));
 sky130_fd_sc_hd__a311oi_1 \u_rx_path/u_bit_sync/_14_  (.A1(\u_rx_path/u_bit_sync/phase [0]),
    .A2(\u_rx_path/u_bit_sync/phase [1]),
    .A3(\u_rx_path/u_bit_sync/_03_ ),
    .B1(\u_rx_path/u_bit_sync/_04_ ),
    .C1(\u_rx_path/net40 ),
    .Y(\u_rx_path/u_bit_sync/_01_ [3]));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_bit_sync/_15_  (.A(\u_rx_path/dp_sync ),
    .B(\u_rx_path/dm_sync ),
    .X(\u_rx_path/u_bit_sync/_00_ ));
 sky130_fd_sc_hd__nor4b_1 \u_rx_path/u_bit_sync/_16_  (.A(\u_rx_path/u_bit_sync/phase [0]),
    .B(\u_rx_path/net40 ),
    .C(\u_rx_path/u_bit_sync/_03_ ),
    .D_N(\u_rx_path/u_bit_sync/phase [1]),
    .Y(\u_rx_path/u_bit_sync/is_center ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_bit_sync/_17_  (.A(\u_rx_path/u_bit_sync/phase [2]),
    .Y(\u_rx_path/u_bit_sync/_05_ ));
 sky130_fd_sc_hd__nand3b_1 \u_rx_path/u_bit_sync/_18_  (.A_N(\u_rx_path/u_bit_sync/phase [3]),
    .B(\u_rx_path/u_bit_sync/phase [1]),
    .C(\u_rx_path/u_bit_sync/phase [0]),
    .Y(\u_rx_path/u_bit_sync/_06_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_bit_sync/_19_  (.A(\u_rx_path/u_bit_sync/phase [0]),
    .B(\u_rx_path/u_bit_sync/phase [1]),
    .C(\u_rx_path/u_bit_sync/phase [2]),
    .X(\u_rx_path/u_bit_sync/_07_ ));
 sky130_fd_sc_hd__a211oi_1 \u_rx_path/u_bit_sync/_20_  (.A1(\u_rx_path/u_bit_sync/_05_ ),
    .A2(\u_rx_path/u_bit_sync/_06_ ),
    .B1(\u_rx_path/u_bit_sync/_07_ ),
    .C1(\u_rx_path/net40 ),
    .Y(\u_rx_path/u_bit_sync/_01_ [2]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_sync/_21_  (.CLK(clknet_leaf_24_clk_144),
    .D(rxd),
    .SET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_bit_sync/rxd_ff1 ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_sync/_22_  (.CLK(clknet_leaf_23_clk_144),
    .D(\u_rx_path/u_bit_sync/rxd_ff1 ),
    .SET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_bit_sync/rxd_ff2 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_23_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_bit_sync/is_center ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/bit_strobe ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_sync/_24_  (.CLK(clknet_leaf_24_clk_144),
    .D(\u_rx_path/u_bit_sync/rxd_ff2 ),
    .SET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/bit_level ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_sync/_25_  (.CLK(clknet_leaf_24_clk_144),
    .D(\u_rx_path/u_bit_sync/_00_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/bit_is_jk ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_26_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_bit_sync/_01_ [0]),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_bit_sync/phase [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_27_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_bit_sync/_01_ [1]),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_bit_sync/phase [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_28_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_bit_sync/_01_ [2]),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_bit_sync/phase [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_29_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_bit_sync/_01_ [3]),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_bit_sync/phase [3]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_sync/_30_  (.CLK(clknet_leaf_15_clk_144),
    .D(dp),
    .SET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_bit_sync/dp_ff1 ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_bit_sync/_31_  (.CLK(clknet_leaf_14_clk_144),
    .D(\u_rx_path/u_bit_sync/dp_ff1 ),
    .SET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/dp_sync ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_32_  (.CLK(clknet_leaf_15_clk_144),
    .D(dm),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_bit_sync/dm_ff1 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_bit_sync/_33_  (.CLK(clknet_leaf_15_clk_144),
    .D(\u_rx_path/u_bit_sync/dm_ff1 ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/dm_sync ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_nrzi_decoder/_05_  (.A(\u_rx_path/bit_strobe ),
    .B(\u_rx_path/bit_is_jk ),
    .X(\u_rx_path/u_nrzi_decoder/_00_ ));
 sky130_fd_sc_hd__mux2_2 \u_rx_path/u_nrzi_decoder/_06_  (.A0(\u_rx_path/u_nrzi_decoder/prev_level ),
    .A1(\u_rx_path/bit_level ),
    .S(\u_rx_path/u_nrzi_decoder/_00_ ),
    .X(\u_rx_path/u_nrzi_decoder/_01_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_nrzi_decoder/_07_  (.A(\u_rx_path/bit_level ),
    .B(\u_rx_path/u_nrzi_decoder/prev_level ),
    .X(\u_rx_path/u_nrzi_decoder/_03_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_nrzi_decoder/_08_  (.A1(\u_rx_path/bit_strobe ),
    .A2(\u_rx_path/bit_is_jk ),
    .B1(\u_rx_path/data_bit ),
    .Y(\u_rx_path/u_nrzi_decoder/_04_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_nrzi_decoder/_09_  (.A1(\u_rx_path/u_nrzi_decoder/_00_ ),
    .A2(\u_rx_path/u_nrzi_decoder/_03_ ),
    .B1(\u_rx_path/u_nrzi_decoder/_04_ ),
    .Y(\u_rx_path/u_nrzi_decoder/_02_ ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_nrzi_decoder/_10_  (.CLK(clknet_leaf_24_clk_144),
    .D(\u_rx_path/u_nrzi_decoder/_01_ ),
    .SET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_nrzi_decoder/prev_level ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_nrzi_decoder/_11_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_nrzi_decoder/_02_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/data_bit ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_nrzi_decoder/_12_  (.CLK(clknet_leaf_24_clk_144),
    .D(\u_rx_path/u_nrzi_decoder/_00_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/data_strobe ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_rx_cdc/_117_  (.A(\u_rx_path/u_rx_cdc/full_q ),
    .B_N(\u_rx_path/rx_byte_valid_144 ),
    .Y(\u_rx_path/u_rx_cdc/_023_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_cdc/_119_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/wptr_bin [2]),
    .D(\u_rx_path/u_rx_cdc/_023_ ),
    .Y(\u_rx_path/u_rx_cdc/_025_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_cdc/_120_  (.A(\u_rx_path/u_rx_cdc/_025_ ),
    .Y(\u_rx_path/u_rx_cdc/_026_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_cdc/_121_  (.A1(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .A2(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .A3(\u_rx_path/u_rx_cdc/_023_ ),
    .B1(\u_rx_path/u_rx_cdc/wptr_bin [2]),
    .Y(\u_rx_path/u_rx_cdc/_027_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_122_  (.A(\u_rx_path/u_rx_cdc/_026_ ),
    .B(\u_rx_path/u_rx_cdc/_027_ ),
    .Y(\u_rx_path/u_rx_cdc/wptr_bin_next [2]));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_cdc/_123_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/_023_ ),
    .X(\u_rx_path/u_rx_cdc/_028_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_124_  (.A1(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .A2(\u_rx_path/u_rx_cdc/_023_ ),
    .B1(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .Y(\u_rx_path/u_rx_cdc/_029_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_125_  (.A(\u_rx_path/u_rx_cdc/_028_ ),
    .B(\u_rx_path/u_rx_cdc/_029_ ),
    .Y(\u_rx_path/u_rx_cdc/wptr_bin_next [1]));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_126_  (.A(\u_rx_path/u_rx_cdc/rptr_gray [1]),
    .B(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [1]),
    .Y(\u_rx_path/u_rx_cdc/_030_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_127_  (.A(\u_rx_path/u_rx_cdc/rptr_gray [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [0]),
    .Y(\u_rx_path/u_rx_cdc/_031_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_128_  (.A(\u_rx_path/u_rx_cdc/rptr_gray [2]),
    .B(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [2]),
    .Y(\u_rx_path/u_rx_cdc/_032_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_129_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [3]),
    .B(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [3]),
    .Y(\u_rx_path/u_rx_cdc/_033_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_cdc/_130_  (.A(\u_rx_path/u_rx_cdc/_030_ ),
    .B(\u_rx_path/u_rx_cdc/_031_ ),
    .C(\u_rx_path/u_rx_cdc/_032_ ),
    .D(\u_rx_path/u_rx_cdc/_033_ ),
    .Y(\u_rx_path/u_rx_cdc/_034_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_132_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [3]),
    .B(\u_rx_path/u_rx_cdc/_027_ ),
    .Y(\u_rx_path/u_rx_cdc/wptr_gray_next [2]));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_133_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [2]),
    .B(\u_rx_path/u_rx_cdc/_029_ ),
    .Y(\u_rx_path/u_rx_cdc/wptr_gray_next [1]));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_134_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/_023_ ),
    .Y(\u_rx_path/u_rx_cdc/_035_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_135_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .B(\u_rx_path/u_rx_cdc/_035_ ),
    .Y(\u_rx_path/u_rx_cdc/wptr_gray_next [0]));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_136_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [3]),
    .B(\u_rx_path/u_rx_cdc/_025_ ),
    .Y(\u_rx_path/u_rx_cdc/wptr_bin_next [3]));
 sky130_fd_sc_hd__and2_2 \u_rx_path/u_rx_cdc/_137_  (.A(\u_rx_path/rst_144_n ),
    .B(\u_rx_path/rst_utmi_n ),
    .X(\u_rx_path/u_rx_cdc/fifo_rst_n ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_cdc/_138_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/_023_ ),
    .X(\u_rx_path/u_rx_cdc/wptr_bin_next [0]));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_cdc/_141_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .X(\u_rx_path/u_rx_cdc/_038_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_142_  (.A1(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .A2(\u_rx_path/u_rx_cdc/net37 ),
    .B1(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .Y(\u_rx_path/u_rx_cdc/_039_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_143_  (.A1(\u_rx_path/u_rx_cdc/net37 ),
    .A2(\u_rx_path/u_rx_cdc/_038_ ),
    .B1(\u_rx_path/u_rx_cdc/_039_ ),
    .Y(\u_rx_path/u_rx_cdc/rptr_bin_next [1]));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_cdc/_145_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .X(\u_rx_path/u_rx_cdc/_041_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_148_  (.A1(\u_rx_path/u_rx_cdc/net37 ),
    .A2(\u_rx_path/u_rx_cdc/_038_ ),
    .B1(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .Y(\u_rx_path/u_rx_cdc/_044_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_149_  (.A1(\u_rx_path/u_rx_cdc/net37 ),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/_044_ ),
    .Y(\u_rx_path/u_rx_cdc/rptr_bin_next [2]));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_cdc/_150_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .X(\u_rx_path/u_rx_cdc/rptr_bin_next [0]));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_151_  (.A(\u_rx_path/u_rx_cdc/net37 ),
    .B(\u_rx_path/u_rx_cdc/_041_ ),
    .Y(\u_rx_path/u_rx_cdc/_045_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_152_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [3]),
    .B(\u_rx_path/u_rx_cdc/_045_ ),
    .Y(\u_rx_path/u_rx_cdc/rptr_bin_next [3]));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_153_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .B(\u_rx_path/u_rx_cdc/_039_ ),
    .Y(\u_rx_path/u_rx_cdc/rptr_gray_next [1]));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_154_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_046_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_155_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .B(\u_rx_path/u_rx_cdc/_046_ ),
    .Y(\u_rx_path/u_rx_cdc/rptr_gray_next [0]));
 sky130_fd_sc_hd__nand3b_1 \u_rx_path/u_rx_cdc/_156_  (.A_N(\u_rx_path/u_rx_cdc/wptr_bin [2]),
    .B(\u_rx_path/u_rx_cdc/_023_ ),
    .C(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Y(\u_rx_path/u_rx_cdc/_047_ ));
 sky130_fd_sc_hd__nor3_2 \u_rx_path/u_rx_cdc/_157_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/_047_ ),
    .Y(\u_rx_path/u_rx_cdc/_002_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_cdc/_158_  (.A_N(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .Y(\u_rx_path/u_rx_cdc/_048_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_159_  (.A(\u_rx_path/u_rx_cdc/_047_ ),
    .B(\u_rx_path/u_rx_cdc/_048_ ),
    .Y(\u_rx_path/u_rx_cdc/_008_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_cdc/_160_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [2]),
    .B(\u_rx_path/u_rx_cdc/_023_ ),
    .C(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Y(\u_rx_path/u_rx_cdc/_049_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_cdc/_161_  (.A_N(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .Y(\u_rx_path/u_rx_cdc/_050_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_162_  (.A(\u_rx_path/u_rx_cdc/_049_ ),
    .B(\u_rx_path/u_rx_cdc/_050_ ),
    .Y(\u_rx_path/u_rx_cdc/_003_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_163_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .Y(\u_rx_path/u_rx_cdc/_051_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_164_  (.A(\u_rx_path/u_rx_cdc/_051_ ),
    .B(\u_rx_path/u_rx_cdc/_047_ ),
    .Y(\u_rx_path/u_rx_cdc/_001_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_165_  (.A(\u_rx_path/u_rx_cdc/_047_ ),
    .B(\u_rx_path/u_rx_cdc/_050_ ),
    .Y(\u_rx_path/u_rx_cdc/_007_ ));
 sky130_fd_sc_hd__nor2_2 \u_rx_path/u_rx_cdc/_166_  (.A(\u_rx_path/u_rx_cdc/_051_ ),
    .B(\u_rx_path/u_rx_cdc/_049_ ),
    .Y(\u_rx_path/u_rx_cdc/_006_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_167_  (.A(\u_rx_path/u_rx_cdc/_048_ ),
    .B(\u_rx_path/u_rx_cdc/_049_ ),
    .Y(\u_rx_path/u_rx_cdc/_004_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_cdc/_168_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [0]),
    .X(\u_rx_path/u_rx_cdc/_052_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_169_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [3]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [3]),
    .Y(\u_rx_path/u_rx_cdc/_053_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_170_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [2]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [2]),
    .Y(\u_rx_path/u_rx_cdc/_054_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_171_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [1]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [1]),
    .Y(\u_rx_path/u_rx_cdc/_055_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_cdc/_172_  (.A(\u_rx_path/u_rx_cdc/_053_ ),
    .B(\u_rx_path/u_rx_cdc/_054_ ),
    .C(\u_rx_path/u_rx_cdc/_055_ ),
    .Y(\u_rx_path/u_rx_cdc/_056_ ));
 sky130_fd_sc_hd__o31ai_1 \u_rx_path/u_rx_cdc/_173_  (.A1(\u_rx_path/u_rx_cdc/_023_ ),
    .A2(\u_rx_path/u_rx_cdc/_052_ ),
    .A3(\u_rx_path/u_rx_cdc/_056_ ),
    .B1(\u_rx_path/u_rx_cdc/rxactive_hold_144 ),
    .Y(\u_rx_path/u_rx_cdc/_057_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_cdc/_174_  (.A_N(\u_rx_path/net41 ),
    .B(\u_rx_path/u_rx_cdc/_057_ ),
    .Y(\u_rx_path/u_rx_cdc/rxactive_hold_next ));
 sky130_fd_sc_hd__and3b_1 \u_rx_path/u_rx_cdc/_175_  (.A_N(\u_rx_path/net41 ),
    .B(\u_rx_path/rx_error_144 ),
    .C(\u_rx_path/u_rx_cdc/_057_ ),
    .X(\u_rx_path/u_rx_cdc/_000_ ));
 sky130_fd_sc_hd__nor3_2 \u_rx_path/u_rx_cdc/_176_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/_049_ ),
    .Y(\u_rx_path/u_rx_cdc/_005_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_177_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [3]),
    .B(\u_rx_path/u_rx_cdc/_044_ ),
    .Y(\u_rx_path/u_rx_cdc/rptr_gray_next [2]));
 sky130_fd_sc_hd__xor3_1 \u_rx_path/u_rx_cdc/_178_  (.A(\u_rx_path/u_rx_cdc/wptr_gray [3]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [2]),
    .C(\u_rx_path/u_rx_cdc/_027_ ),
    .X(\u_rx_path/u_rx_cdc/_058_ ));
 sky130_fd_sc_hd__xnor3_1 \u_rx_path/u_rx_cdc/_179_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [2]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [1]),
    .C(\u_rx_path/u_rx_cdc/_029_ ),
    .X(\u_rx_path/u_rx_cdc/_059_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_cdc/_180_  (.A(\u_rx_path/u_rx_cdc/_025_ ),
    .B(\u_rx_path/u_rx_cdc/_053_ ),
    .Y(\u_rx_path/u_rx_cdc/_060_ ));
 sky130_fd_sc_hd__xnor3_1 \u_rx_path/u_rx_cdc/_181_  (.A(\u_rx_path/u_rx_cdc/wptr_bin [1]),
    .B(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [0]),
    .C(\u_rx_path/u_rx_cdc/_035_ ),
    .X(\u_rx_path/u_rx_cdc/_061_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_cdc/_182_  (.A(\u_rx_path/u_rx_cdc/_058_ ),
    .B(\u_rx_path/u_rx_cdc/_059_ ),
    .C(\u_rx_path/u_rx_cdc/_060_ ),
    .D(\u_rx_path/u_rx_cdc/_061_ ),
    .Y(\u_rx_path/u_rx_cdc/full_next ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_cdc/_183_  (.A(Reset),
    .Y(\u_rx_path/u_rx_cdc/_009_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_cdc/_184_  (.A(Reset),
    .Y(\u_rx_path/u_rx_cdc/_010_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_cdc/_185_  (.A(Reset),
    .Y(\u_rx_path/u_rx_cdc/_011_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_cdc/_186_  (.A(Reset),
    .Y(\u_rx_path/u_rx_cdc/_012_ ));
 sky130_fd_sc_hd__nor3b_2 \u_rx_path/u_rx_cdc/_187_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .C_N(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .Y(\u_rx_path/u_rx_cdc/_062_ ));
 sky130_fd_sc_hd__and3b_1 \u_rx_path/u_rx_cdc/_188_  (.A_N(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .X(\u_rx_path/u_rx_cdc/_063_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_190_  (.A1(\u_rx_path/u_rx_cdc/mem[7] [6]),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/net36 ),
    .B2(\u_rx_path/u_rx_cdc/mem[2] [6]),
    .C1(\u_rx_path/u_rx_cdc/_063_ ),
    .C2(\u_rx_path/u_rx_cdc/mem[6] [6]),
    .Y(\u_rx_path/u_rx_cdc/_065_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_cdc/_191_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .C(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .Y(\u_rx_path/u_rx_cdc/_066_ ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_rx_cdc/_192_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .B_N(\u_rx_path/u_rx_cdc/_038_ ),
    .Y(\u_rx_path/u_rx_cdc/_067_ ));
 sky130_fd_sc_hd__and3b_1 \u_rx_path/u_rx_cdc/_194_  (.A_N(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .C(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .X(\u_rx_path/u_rx_cdc/_069_ ));
 sky130_fd_sc_hd__nor3b_2 \u_rx_path/u_rx_cdc/_196_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .C_N(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .Y(\u_rx_path/u_rx_cdc/_071_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_cdc/_197_  (.A1(\u_rx_path/u_rx_cdc/mem[5] [6]),
    .A2(\u_rx_path/u_rx_cdc/_069_ ),
    .B1(\u_rx_path/u_rx_cdc/_071_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[4] [6]),
    .X(\u_rx_path/u_rx_cdc/_072_ ));
 sky130_fd_sc_hd__a221oi_1 \u_rx_path/u_rx_cdc/_198_  (.A1(\u_rx_path/u_rx_cdc/mem[0] [6]),
    .A2(\u_rx_path/u_rx_cdc/net35 ),
    .B1(\u_rx_path/u_rx_cdc/net32 ),
    .B2(\u_rx_path/u_rx_cdc/mem[3] [6]),
    .C1(\u_rx_path/u_rx_cdc/_072_ ),
    .Y(\u_rx_path/u_rx_cdc/_073_ ));
 sky130_fd_sc_hd__nor3b_1 \u_rx_path/u_rx_cdc/_199_  (.A(\u_rx_path/u_rx_cdc/rptr_bin [1]),
    .B(\u_rx_path/u_rx_cdc/rptr_bin [2]),
    .C_N(\u_rx_path/u_rx_cdc/rptr_bin [0]),
    .Y(\u_rx_path/u_rx_cdc/_074_ ));
 sky130_fd_sc_hd__a21boi_0 \u_rx_path/u_rx_cdc/_200_  (.A1(\u_rx_path/u_rx_cdc/mem[1] [6]),
    .A2(\u_rx_path/u_rx_cdc/net34 ),
    .B1_N(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_075_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_201_  (.A(DataIn[6]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_076_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_cdc/_202_  (.A1(\u_rx_path/u_rx_cdc/_065_ ),
    .A2(\u_rx_path/u_rx_cdc/_073_ ),
    .A3(\u_rx_path/u_rx_cdc/_075_ ),
    .B1(\u_rx_path/u_rx_cdc/_076_ ),
    .Y(\u_rx_path/u_rx_cdc/_013_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_203_  (.A(\u_rx_path/u_rx_cdc/mem[2] [5]),
    .B(\u_rx_path/u_rx_cdc/net36 ),
    .Y(\u_rx_path/u_rx_cdc/_077_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_204_  (.A1(\u_rx_path/u_rx_cdc/mem[1] [5]),
    .A2(\u_rx_path/u_rx_cdc/net34 ),
    .B1(\u_rx_path/u_rx_cdc/_071_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[4] [5]),
    .C1(\u_rx_path/u_rx_cdc/mem[7] [5]),
    .C2(\u_rx_path/u_rx_cdc/_041_ ),
    .Y(\u_rx_path/u_rx_cdc/_078_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_cdc/_205_  (.A1(\u_rx_path/u_rx_cdc/mem[6] [5]),
    .A2(\u_rx_path/u_rx_cdc/_063_ ),
    .B1(\u_rx_path/u_rx_cdc/_069_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[5] [5]),
    .X(\u_rx_path/u_rx_cdc/_079_ ));
 sky130_fd_sc_hd__a221oi_1 \u_rx_path/u_rx_cdc/_206_  (.A1(\u_rx_path/u_rx_cdc/mem[0] [5]),
    .A2(\u_rx_path/u_rx_cdc/net35 ),
    .B1(\u_rx_path/u_rx_cdc/net32 ),
    .B2(\u_rx_path/u_rx_cdc/mem[3] [5]),
    .C1(\u_rx_path/u_rx_cdc/_079_ ),
    .Y(\u_rx_path/u_rx_cdc/_080_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_207_  (.A(DataIn[5]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_081_ ));
 sky130_fd_sc_hd__a41oi_1 \u_rx_path/u_rx_cdc/_208_  (.A1(\u_rx_path/u_rx_cdc/net37 ),
    .A2(\u_rx_path/u_rx_cdc/_077_ ),
    .A3(\u_rx_path/u_rx_cdc/_078_ ),
    .A4(\u_rx_path/u_rx_cdc/_080_ ),
    .B1(\u_rx_path/u_rx_cdc/_081_ ),
    .Y(\u_rx_path/u_rx_cdc/_014_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_209_  (.A1(\u_rx_path/u_rx_cdc/mem[7] [4]),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/net32 ),
    .B2(\u_rx_path/u_rx_cdc/mem[3] [4]),
    .C1(\u_rx_path/u_rx_cdc/net36 ),
    .C2(\u_rx_path/u_rx_cdc/mem[2] [4]),
    .Y(\u_rx_path/u_rx_cdc/_082_ ));
 sky130_fd_sc_hd__a21boi_0 \u_rx_path/u_rx_cdc/_210_  (.A1(\u_rx_path/u_rx_cdc/mem[6] [4]),
    .A2(\u_rx_path/u_rx_cdc/_063_ ),
    .B1_N(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_083_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_cdc/_211_  (.A1(\u_rx_path/u_rx_cdc/mem[0] [4]),
    .A2(\u_rx_path/u_rx_cdc/net35 ),
    .B1(\u_rx_path/u_rx_cdc/_069_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[5] [4]),
    .X(\u_rx_path/u_rx_cdc/_084_ ));
 sky130_fd_sc_hd__a221oi_1 \u_rx_path/u_rx_cdc/_212_  (.A1(\u_rx_path/u_rx_cdc/mem[1] [4]),
    .A2(\u_rx_path/u_rx_cdc/_074_ ),
    .B1(\u_rx_path/u_rx_cdc/_071_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[4] [4]),
    .C1(\u_rx_path/u_rx_cdc/_084_ ),
    .Y(\u_rx_path/u_rx_cdc/_085_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_213_  (.A(DataIn[4]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_086_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_cdc/_214_  (.A1(\u_rx_path/u_rx_cdc/_082_ ),
    .A2(\u_rx_path/u_rx_cdc/_083_ ),
    .A3(\u_rx_path/u_rx_cdc/_085_ ),
    .B1(\u_rx_path/u_rx_cdc/_086_ ),
    .Y(\u_rx_path/u_rx_cdc/_015_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_215_  (.A1(\u_rx_path/u_rx_cdc/mem[7] [3]),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/net36 ),
    .B2(\u_rx_path/u_rx_cdc/mem[2] [3]),
    .C1(\u_rx_path/u_rx_cdc/net32 ),
    .C2(\u_rx_path/u_rx_cdc/mem[3] [3]),
    .Y(\u_rx_path/u_rx_cdc/_087_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_216_  (.A(\u_rx_path/u_rx_cdc/mem[1] [3]),
    .B(\u_rx_path/u_rx_cdc/net34 ),
    .Y(\u_rx_path/u_rx_cdc/_088_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_217_  (.A(\u_rx_path/u_rx_cdc/mem[4] [3]),
    .B(\u_rx_path/u_rx_cdc/_071_ ),
    .Y(\u_rx_path/u_rx_cdc/_089_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_218_  (.A1(\u_rx_path/u_rx_cdc/mem[0] [3]),
    .A2(\u_rx_path/u_rx_cdc/net35 ),
    .B1(\u_rx_path/u_rx_cdc/_063_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[6] [3]),
    .C1(\u_rx_path/u_rx_cdc/mem[5] [3]),
    .C2(\u_rx_path/u_rx_cdc/_069_ ),
    .Y(\u_rx_path/u_rx_cdc/_090_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_cdc/_219_  (.A(\u_rx_path/u_rx_cdc/net37 ),
    .B(\u_rx_path/u_rx_cdc/_088_ ),
    .C(\u_rx_path/u_rx_cdc/_089_ ),
    .D(\u_rx_path/u_rx_cdc/_090_ ),
    .X(\u_rx_path/u_rx_cdc/_091_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_220_  (.A(DataIn[3]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_092_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_221_  (.A1(\u_rx_path/u_rx_cdc/_087_ ),
    .A2(\u_rx_path/u_rx_cdc/_091_ ),
    .B1(\u_rx_path/u_rx_cdc/_092_ ),
    .Y(\u_rx_path/u_rx_cdc/_016_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_222_  (.A1(\u_rx_path/u_rx_cdc/mem[7] [2]),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/net35 ),
    .B2(\u_rx_path/u_rx_cdc/mem[0] [2]),
    .C1(\u_rx_path/u_rx_cdc/_063_ ),
    .C2(\u_rx_path/u_rx_cdc/mem[6] [2]),
    .Y(\u_rx_path/u_rx_cdc/_093_ ));
 sky130_fd_sc_hd__a22oi_1 \u_rx_path/u_rx_cdc/_223_  (.A1(\u_rx_path/u_rx_cdc/mem[2] [2]),
    .A2(\u_rx_path/u_rx_cdc/net36 ),
    .B1(\u_rx_path/u_rx_cdc/net32 ),
    .B2(\u_rx_path/u_rx_cdc/mem[3] [2]),
    .Y(\u_rx_path/u_rx_cdc/_094_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_224_  (.A1(\u_rx_path/u_rx_cdc/mem[1] [2]),
    .A2(\u_rx_path/u_rx_cdc/net34 ),
    .B1(\u_rx_path/u_rx_cdc/_071_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[4] [2]),
    .C1(\u_rx_path/u_rx_cdc/_069_ ),
    .C2(\u_rx_path/u_rx_cdc/mem[5] [2]),
    .Y(\u_rx_path/u_rx_cdc/_095_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_225_  (.A(DataIn[2]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_096_ ));
 sky130_fd_sc_hd__a41oi_1 \u_rx_path/u_rx_cdc/_226_  (.A1(\u_rx_path/u_rx_cdc/net37 ),
    .A2(\u_rx_path/u_rx_cdc/_093_ ),
    .A3(\u_rx_path/u_rx_cdc/_094_ ),
    .A4(\u_rx_path/u_rx_cdc/_095_ ),
    .B1(\u_rx_path/u_rx_cdc/_096_ ),
    .Y(\u_rx_path/u_rx_cdc/_017_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_227_  (.A1(\u_rx_path/u_rx_cdc/mem[2] [1]),
    .A2(\u_rx_path/u_rx_cdc/net36 ),
    .B1(\u_rx_path/u_rx_cdc/_069_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[5] [1]),
    .C1(\u_rx_path/u_rx_cdc/mem[1] [1]),
    .C2(\u_rx_path/u_rx_cdc/net34 ),
    .Y(\u_rx_path/u_rx_cdc/_097_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_228_  (.A1(\u_rx_path/u_rx_cdc/mem[7] [1]),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/net35 ),
    .B2(\u_rx_path/u_rx_cdc/mem[0] [1]),
    .C1(\u_rx_path/u_rx_cdc/_063_ ),
    .C2(\u_rx_path/u_rx_cdc/mem[6] [1]),
    .Y(\u_rx_path/u_rx_cdc/_098_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_cdc/_229_  (.A(\u_rx_path/u_rx_cdc/_097_ ),
    .B(\u_rx_path/u_rx_cdc/_098_ ),
    .X(\u_rx_path/u_rx_cdc/_099_ ));
 sky130_fd_sc_hd__a22oi_1 \u_rx_path/u_rx_cdc/_230_  (.A1(\u_rx_path/u_rx_cdc/mem[4] [1]),
    .A2(\u_rx_path/u_rx_cdc/_071_ ),
    .B1(\u_rx_path/u_rx_cdc/net32 ),
    .B2(\u_rx_path/u_rx_cdc/mem[3] [1]),
    .Y(\u_rx_path/u_rx_cdc/_100_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_231_  (.A(DataIn[1]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_101_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_cdc/_232_  (.A1(\u_rx_path/u_rx_cdc/net37 ),
    .A2(\u_rx_path/u_rx_cdc/_099_ ),
    .A3(\u_rx_path/u_rx_cdc/_100_ ),
    .B1(\u_rx_path/u_rx_cdc/_101_ ),
    .Y(\u_rx_path/u_rx_cdc/_018_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_233_  (.A1(\u_rx_path/u_rx_cdc/mem[6] [0]),
    .A2(\u_rx_path/u_rx_cdc/_063_ ),
    .B1(\u_rx_path/u_rx_cdc/_069_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[5] [0]),
    .C1(\u_rx_path/u_rx_cdc/net32 ),
    .C2(\u_rx_path/u_rx_cdc/mem[3] [0]),
    .Y(\u_rx_path/u_rx_cdc/_102_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_234_  (.A(\u_rx_path/u_rx_cdc/mem[1] [0]),
    .B(\u_rx_path/u_rx_cdc/_074_ ),
    .Y(\u_rx_path/u_rx_cdc/_103_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_cdc/_235_  (.A(\u_rx_path/u_rx_cdc/mem[7] [0]),
    .B(\u_rx_path/u_rx_cdc/_041_ ),
    .Y(\u_rx_path/u_rx_cdc/_104_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_236_  (.A1(\u_rx_path/u_rx_cdc/mem[0] [0]),
    .A2(\u_rx_path/u_rx_cdc/net35 ),
    .B1(\u_rx_path/u_rx_cdc/net36 ),
    .B2(\u_rx_path/u_rx_cdc/mem[2] [0]),
    .C1(\u_rx_path/u_rx_cdc/_071_ ),
    .C2(\u_rx_path/u_rx_cdc/mem[4] [0]),
    .Y(\u_rx_path/u_rx_cdc/_105_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_cdc/_237_  (.A(\u_rx_path/u_rx_cdc/net37 ),
    .B(\u_rx_path/u_rx_cdc/_103_ ),
    .C(\u_rx_path/u_rx_cdc/_104_ ),
    .D(\u_rx_path/u_rx_cdc/_105_ ),
    .X(\u_rx_path/u_rx_cdc/_106_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_238_  (.A(DataIn[0]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_107_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_cdc/_239_  (.A1(\u_rx_path/u_rx_cdc/_102_ ),
    .A2(\u_rx_path/u_rx_cdc/_106_ ),
    .B1(\u_rx_path/u_rx_cdc/_107_ ),
    .Y(\u_rx_path/u_rx_cdc/_019_ ));
 sky130_fd_sc_hd__a222oi_1 \u_rx_path/u_rx_cdc/_240_  (.A1(\u_rx_path/u_rx_cdc/mem[1] [7]),
    .A2(\u_rx_path/u_rx_cdc/_074_ ),
    .B1(\u_rx_path/u_rx_cdc/net32 ),
    .B2(\u_rx_path/u_rx_cdc/mem[3] [7]),
    .C1(\u_rx_path/u_rx_cdc/_071_ ),
    .C2(\u_rx_path/u_rx_cdc/mem[4] [7]),
    .Y(\u_rx_path/u_rx_cdc/_108_ ));
 sky130_fd_sc_hd__a21boi_0 \u_rx_path/u_rx_cdc/_241_  (.A1(\u_rx_path/u_rx_cdc/mem[5] [7]),
    .A2(\u_rx_path/u_rx_cdc/_069_ ),
    .B1_N(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_109_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_cdc/_242_  (.A1(\u_rx_path/u_rx_cdc/mem[0] [7]),
    .A2(\u_rx_path/u_rx_cdc/net35 ),
    .B1(\u_rx_path/u_rx_cdc/net36 ),
    .B2(\u_rx_path/u_rx_cdc/mem[2] [7]),
    .X(\u_rx_path/u_rx_cdc/_110_ ));
 sky130_fd_sc_hd__a221oi_1 \u_rx_path/u_rx_cdc/_243_  (.A1(\u_rx_path/u_rx_cdc/mem[7] [7]),
    .A2(\u_rx_path/u_rx_cdc/_041_ ),
    .B1(\u_rx_path/u_rx_cdc/_063_ ),
    .B2(\u_rx_path/u_rx_cdc/mem[6] [7]),
    .C1(\u_rx_path/u_rx_cdc/_110_ ),
    .Y(\u_rx_path/u_rx_cdc/_111_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_cdc/_244_  (.A(DataIn[7]),
    .B(\u_rx_path/u_rx_cdc/net37 ),
    .Y(\u_rx_path/u_rx_cdc/_112_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_cdc/_245_  (.A1(\u_rx_path/u_rx_cdc/_108_ ),
    .A2(\u_rx_path/u_rx_cdc/_109_ ),
    .A3(\u_rx_path/u_rx_cdc/_111_ ),
    .B1(\u_rx_path/u_rx_cdc/_112_ ),
    .Y(\u_rx_path/u_rx_cdc/_020_ ));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_246_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_247_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_248_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_249_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_250_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_251_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_252_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_253_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/net28 ),
    .Q(\u_rx_path/u_rx_cdc/mem[2] [7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_254_  (.CLK(clknet_leaf_12_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_255_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_256_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_257_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_258_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_259_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_260_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_261_  (.CLK(clknet_leaf_11_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/net25 ),
    .Q(\u_rx_path/u_rx_cdc/mem[1] [7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_262_  (.CLK(clknet_leaf_12_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_263_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_264_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_265_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_266_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_267_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_268_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_269_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/_006_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[7] [7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_270_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_271_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_272_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_273_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_274_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_275_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_276_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_277_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/net23 ),
    .Q(\u_rx_path/u_rx_cdc/mem[4] [7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_278_  (.CLK(clknet_leaf_12_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/net24 ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_279_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/_004_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_280_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net24 ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_281_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/_004_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_282_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/net24 ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_283_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net24 ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_284_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net24 ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_285_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/net24 ),
    .Q(\u_rx_path/u_rx_cdc/mem[6] [7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_286_  (.CLK(clknet_leaf_12_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/_003_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_287_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/net27 ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_288_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net27 ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_289_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/net27 ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_290_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/_003_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_291_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net27 ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_292_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net27 ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_293_  (.CLK(clknet_leaf_12_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/_003_ ),
    .Q(\u_rx_path/u_rx_cdc/mem[5] [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_294_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_019_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(DataIn[0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_295_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_018_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(DataIn[1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_296_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_017_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(DataIn[2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_297_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_016_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(DataIn[3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_298_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_015_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(DataIn[4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_299_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_014_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(DataIn[5]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_300_  (.CLK(clknet_2_2__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_013_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(DataIn[6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_301_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_020_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(DataIn[7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_302_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_303_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_304_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_305_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_306_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_307_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_308_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_309_  (.CLK(clknet_leaf_9_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/net29 ),
    .Q(\u_rx_path/u_rx_cdc/mem[0] [7]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_310_  (.CLK(clknet_leaf_12_clk_144),
    .D(\u_rx_path/rx_byte_144 [0]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [0]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_311_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/rx_byte_144 [1]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [1]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_312_  (.CLK(clknet_leaf_8_clk_144),
    .D(\u_rx_path/rx_byte_144 [2]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [2]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_313_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/rx_byte_144 [3]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [3]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_314_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [4]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [4]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_315_  (.CLK(clknet_leaf_7_clk_144),
    .D(\u_rx_path/rx_byte_144 [5]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [5]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_316_  (.CLK(clknet_leaf_6_clk_144),
    .D(\u_rx_path/rx_byte_144 [6]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [6]));
 sky130_fd_sc_hd__edfxtp_1 \u_rx_path/u_rx_cdc/_317_  (.CLK(clknet_leaf_10_clk_144),
    .D(\u_rx_path/rx_byte_144 [7]),
    .DE(\u_rx_path/u_rx_cdc/net26 ),
    .Q(\u_rx_path/u_rx_cdc/mem[3] [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_318_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rxactive_hold_144 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/u_rx_cdc/rxactive_s1 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_319_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rxactive_s1 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(RxActive));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_320_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rxerror_held_144 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/u_rx_cdc/rxerror_s1 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_321_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rxerror_s1 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(RxError));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_322_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/dp_sync ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/u_rx_cdc/linestate_s1 [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_323_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/dm_sync ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/u_rx_cdc/linestate_s1 [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_324_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/linestate_s1 [0]),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(LineState[0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_325_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/linestate_s1 [1]),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(LineState[1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_326_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/bus_reset_144 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/u_rx_cdc/busreset_s1 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_327_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/busreset_s1 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/BusReset ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_328_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/suspend_144 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/u_rx_cdc/suspend_s1 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_329_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/suspend_s1 ),
    .RESET_B(\u_rx_path/rst_utmi_n ),
    .Q(\u_rx_path/Suspend ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_330_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rxactive_hold_next ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_cdc/rxactive_hold_144 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_331_  (.CLK(clknet_leaf_11_clk_144),
    .D(\u_rx_path/u_rx_cdc/_000_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_cdc/rxerror_held_144 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_332_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_333_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_334_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_335_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_bin [3]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_336_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_337_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_338_  (.CLK(clknet_leaf_24_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_339_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_ws1 [3]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray_ws2 [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_340_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_341_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_342_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_343_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray [3]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_344_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_345_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_346_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_347_  (.CLK(clknet_2_0__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_rs1 [3]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray_rs2 [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_348_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_bin_next [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_bin [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_349_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_bin_next [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_bin [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_350_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_bin_next [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_bin [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_351_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_bin_next [3]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_bin [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_352_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_next [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_353_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_next [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_354_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rptr_gray_next [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/rptr_gray [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_355_  (.CLK(clknet_2_3__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/net37 ),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(RxValid));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_356_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_bin_next [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(\u_rx_path/u_rx_cdc/wptr_bin [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_357_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_bin_next [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(\u_rx_path/u_rx_cdc/wptr_bin [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_358_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_bin_next [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(\u_rx_path/u_rx_cdc/wptr_bin [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_359_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_next [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_360_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_next [1]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_361_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_gray_next [2]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_362_  (.CLK(clknet_leaf_1_clk_144),
    .D(\u_rx_path/u_rx_cdc/wptr_bin_next [3]),
    .RESET_B(\u_rx_path/u_rx_cdc/net39 ),
    .Q(\u_rx_path/u_rx_cdc/wptr_gray [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_363_  (.CLK(clknet_leaf_39_clk_144),
    .D(\u_rx_path/u_rx_cdc/full_next ),
    .RESET_B(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .Q(\u_rx_path/u_rx_cdc/full_q ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_364_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/_113_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/_010_ ),
    .Q(\u_rx_path/u_rx_cdc/rstutmi_meta [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_365_  (.CLK(clknet_2_1__leaf_clk_utmi),
    .D(\u_rx_path/u_rx_cdc/rstutmi_meta [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/_012_ ),
    .Q(\u_rx_path/rst_utmi_n ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_cdc/_366_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/_114_ ),
    .RESET_B(\u_rx_path/u_rx_cdc/_009_ ),
    .Q(\u_rx_path/u_rx_cdc/rst144_meta [0]));
 sky130_fd_sc_hd__dfrtp_4 \u_rx_path/u_rx_cdc/_367_  (.CLK(clknet_leaf_13_clk_144),
    .D(\u_rx_path/u_rx_cdc/rst144_meta [0]),
    .RESET_B(\u_rx_path/u_rx_cdc/_011_ ),
    .Q(\u_rx_path/rst_144_n ));
 sky130_fd_sc_hd__conb_1 \u_rx_path/u_rx_cdc/_368_  (.HI(\u_rx_path/u_rx_cdc/_113_ ));
 sky130_fd_sc_hd__conb_1 \u_rx_path/u_rx_cdc/_369_  (.HI(\u_rx_path/u_rx_cdc/_114_ ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place23  (.A(\u_rx_path/u_rx_cdc/_005_ ),
    .X(\u_rx_path/u_rx_cdc/net23 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place24  (.A(\u_rx_path/u_rx_cdc/_004_ ),
    .X(\u_rx_path/u_rx_cdc/net24 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place25  (.A(\u_rx_path/u_rx_cdc/_007_ ),
    .X(\u_rx_path/u_rx_cdc/net25 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place26  (.A(\u_rx_path/u_rx_cdc/_001_ ),
    .X(\u_rx_path/u_rx_cdc/net26 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place27  (.A(\u_rx_path/u_rx_cdc/_003_ ),
    .X(\u_rx_path/u_rx_cdc/net27 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place28  (.A(\u_rx_path/u_rx_cdc/_008_ ),
    .X(\u_rx_path/u_rx_cdc/net28 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place29  (.A(\u_rx_path/u_rx_cdc/_002_ ),
    .X(\u_rx_path/u_rx_cdc/net29 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place32  (.A(\u_rx_path/u_rx_cdc/_067_ ),
    .X(\u_rx_path/u_rx_cdc/net32 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place34  (.A(\u_rx_path/u_rx_cdc/_074_ ),
    .X(\u_rx_path/u_rx_cdc/net34 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place35  (.A(\u_rx_path/u_rx_cdc/_066_ ),
    .X(\u_rx_path/u_rx_cdc/net35 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place36  (.A(\u_rx_path/u_rx_cdc/_062_ ),
    .X(\u_rx_path/u_rx_cdc/net36 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place37  (.A(\u_rx_path/u_rx_cdc/_034_ ),
    .X(\u_rx_path/u_rx_cdc/net37 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_cdc/place39  (.A(\u_rx_path/u_rx_cdc/fifo_rst_n ),
    .X(\u_rx_path/u_rx_cdc/net39 ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_406_  (.A(\u_rx_path/u_rx_framer/active_cycles [9]),
    .Y(\u_rx_path/u_rx_framer/_118_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_407_  (.A1(\u_rx_path/u_rx_framer/active_cycles [6]),
    .A2(\u_rx_path/u_rx_framer/active_cycles [7]),
    .B1(\u_rx_path/u_rx_framer/active_cycles [8]),
    .Y(\u_rx_path/u_rx_framer/_119_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_408_  (.A(\u_rx_path/u_rx_framer/active_cycles [10]),
    .B(\u_rx_path/u_rx_framer/active_cycles [11]),
    .Y(\u_rx_path/u_rx_framer/_120_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_409_  (.A1(\u_rx_path/u_rx_framer/_118_ ),
    .A2(\u_rx_path/u_rx_framer/_119_ ),
    .B1(\u_rx_path/u_rx_framer/_120_ ),
    .Y(\u_rx_path/u_rx_framer/_121_ ));
 sky130_fd_sc_hd__or4_1 \u_rx_path/u_rx_framer/_410_  (.A(\u_rx_path/u_rx_framer/active_cycles [12]),
    .B(\u_rx_path/u_rx_framer/active_cycles [13]),
    .C(\u_rx_path/u_rx_framer/active_cycles [14]),
    .D(\u_rx_path/u_rx_framer/active_cycles [15]),
    .X(\u_rx_path/u_rx_framer/_122_ ));
 sky130_fd_sc_hd__o211ai_1 \u_rx_path/u_rx_framer/_411_  (.A1(\u_rx_path/u_rx_framer/_121_ ),
    .A2(\u_rx_path/u_rx_framer/_122_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [16]),
    .C1(\u_rx_path/u_rx_framer/active_cycles [17]),
    .Y(\u_rx_path/u_rx_framer/_123_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_412_  (.A(\u_rx_path/u_rx_framer/active_cycles [22]),
    .B(\u_rx_path/u_rx_framer/active_cycles [23]),
    .C(\u_rx_path/u_rx_framer/active_cycles [24]),
    .D(\u_rx_path/u_rx_framer/active_cycles [25]),
    .Y(\u_rx_path/u_rx_framer/_124_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_413_  (.A(\u_rx_path/u_rx_framer/active_cycles [18]),
    .B(\u_rx_path/u_rx_framer/active_cycles [19]),
    .C(\u_rx_path/u_rx_framer/active_cycles [20]),
    .D(\u_rx_path/u_rx_framer/active_cycles [21]),
    .Y(\u_rx_path/u_rx_framer/_125_ ));
 sky130_fd_sc_hd__or4_1 \u_rx_path/u_rx_framer/_414_  (.A(\u_rx_path/u_rx_framer/active_cycles [26]),
    .B(\u_rx_path/u_rx_framer/active_cycles [27]),
    .C(\u_rx_path/u_rx_framer/active_cycles [28]),
    .D(\u_rx_path/u_rx_framer/active_cycles [29]),
    .X(\u_rx_path/u_rx_framer/_126_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_415_  (.A(\u_rx_path/u_rx_framer/active_cycles [30]),
    .B(\u_rx_path/u_rx_framer/active_cycles [31]),
    .C(\u_rx_path/stuff_err ),
    .D(\u_rx_path/u_rx_framer/_126_ ),
    .Y(\u_rx_path/u_rx_framer/_127_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_416_  (.A(\u_rx_path/u_rx_framer/_123_ ),
    .B(\u_rx_path/u_rx_framer/_124_ ),
    .C(\u_rx_path/u_rx_framer/_125_ ),
    .D(\u_rx_path/u_rx_framer/_127_ ),
    .Y(\u_rx_path/u_rx_framer/_128_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_418_  (.A(\u_rx_path/bit_valid ),
    .B(\u_rx_path/net41 ),
    .Y(\u_rx_path/u_rx_framer/_130_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_419_  (.A(\u_rx_path/u_rx_framer/_130_ ),
    .Y(\u_rx_path/u_rx_framer/_131_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_420_  (.A(\u_rx_path/u_rx_framer/bit_count [1]),
    .B(\u_rx_path/u_rx_framer/bit_count [0]),
    .C(\u_rx_path/u_rx_framer/bit_count [2]),
    .D(\u_rx_path/u_rx_framer/_131_ ),
    .Y(\u_rx_path/u_rx_framer/_132_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_421_  (.A(\u_rx_path/u_rx_framer/_128_ ),
    .B(\u_rx_path/u_rx_framer/_132_ ),
    .X(\u_rx_path/u_rx_framer/_133_ ));
 sky130_fd_sc_hd__clkinv_1 \u_rx_path/u_rx_framer/_423_  (.A(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_001_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_424_  (.A(\u_rx_path/u_rx_framer/j_run [17]),
    .B(\u_rx_path/u_rx_framer/j_run [18]),
    .Y(\u_rx_path/u_rx_framer/_135_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_425_  (.A(\u_rx_path/u_rx_framer/j_run [11]),
    .B(\u_rx_path/u_rx_framer/j_run [13]),
    .C(\u_rx_path/u_rx_framer/j_run [14]),
    .Y(\u_rx_path/u_rx_framer/_136_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_426_  (.A(\u_rx_path/u_rx_framer/j_run [7]),
    .B(\u_rx_path/u_rx_framer/j_run [8]),
    .C(\u_rx_path/u_rx_framer/j_run [9]),
    .D(\u_rx_path/u_rx_framer/j_run [10]),
    .Y(\u_rx_path/u_rx_framer/_137_ ));
 sky130_fd_sc_hd__o31ai_1 \u_rx_path/u_rx_framer/_427_  (.A1(\u_rx_path/u_rx_framer/j_run [12]),
    .A2(\u_rx_path/u_rx_framer/j_run [13]),
    .A3(\u_rx_path/u_rx_framer/j_run [14]),
    .B1(\u_rx_path/u_rx_framer/j_run [15]),
    .Y(\u_rx_path/u_rx_framer/_138_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_428_  (.A1(\u_rx_path/u_rx_framer/_136_ ),
    .A2(\u_rx_path/u_rx_framer/_137_ ),
    .B1(\u_rx_path/u_rx_framer/_138_ ),
    .Y(\u_rx_path/u_rx_framer/_139_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_429_  (.A(\u_rx_path/u_rx_framer/j_run [16]),
    .B(\u_rx_path/u_rx_framer/_139_ ),
    .Y(\u_rx_path/u_rx_framer/_140_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_430_  (.A(\u_rx_path/u_rx_framer/j_run [19]),
    .Y(\u_rx_path/u_rx_framer/_141_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_431_  (.A1(\u_rx_path/u_rx_framer/_135_ ),
    .A2(\u_rx_path/u_rx_framer/_140_ ),
    .B1(\u_rx_path/u_rx_framer/_141_ ),
    .Y(\u_rx_path/u_rx_framer/_002_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_432_  (.A(\u_rx_path/u_rx_framer/se0_run [15]),
    .B(\u_rx_path/u_rx_framer/se0_run [16]),
    .C(\u_rx_path/u_rx_framer/se0_run [17]),
    .Y(\u_rx_path/u_rx_framer/_142_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_433_  (.A(\u_rx_path/u_rx_framer/se0_run [9]),
    .B(\u_rx_path/u_rx_framer/se0_run [10]),
    .C(\u_rx_path/u_rx_framer/se0_run [11]),
    .D(\u_rx_path/u_rx_framer/se0_run [14]),
    .Y(\u_rx_path/u_rx_framer/_143_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_434_  (.A(\u_rx_path/u_rx_framer/_142_ ),
    .B(\u_rx_path/u_rx_framer/_143_ ),
    .Y(\u_rx_path/u_rx_framer/_144_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_435_  (.A(\u_rx_path/u_rx_framer/se0_run [12]),
    .B(\u_rx_path/u_rx_framer/se0_run [13]),
    .C(\u_rx_path/u_rx_framer/_144_ ),
    .Y(\u_rx_path/u_rx_framer/_145_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_436_  (.A(\u_rx_path/u_rx_framer/se0_run [18]),
    .B(\u_rx_path/u_rx_framer/se0_run [19]),
    .Y(\u_rx_path/u_rx_framer/_146_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_437_  (.A(\u_rx_path/u_rx_framer/se0_run [3]),
    .B(\u_rx_path/u_rx_framer/se0_run [4]),
    .Y(\u_rx_path/u_rx_framer/_147_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_438_  (.A(\u_rx_path/u_rx_framer/se0_run [5]),
    .B(\u_rx_path/u_rx_framer/se0_run [6]),
    .Y(\u_rx_path/u_rx_framer/_148_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_439_  (.A(\u_rx_path/u_rx_framer/_147_ ),
    .B(\u_rx_path/u_rx_framer/_148_ ),
    .Y(\u_rx_path/u_rx_framer/_149_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_440_  (.A1(\u_rx_path/u_rx_framer/se0_run [7]),
    .A2(\u_rx_path/u_rx_framer/_149_ ),
    .B1(\u_rx_path/u_rx_framer/se0_run [8]),
    .Y(\u_rx_path/u_rx_framer/_150_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_441_  (.A(\u_rx_path/u_rx_framer/_145_ ),
    .B(\u_rx_path/u_rx_framer/_146_ ),
    .C(\u_rx_path/u_rx_framer/_150_ ),
    .Y(\u_rx_path/u_rx_framer/_000_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_442_  (.A(\u_rx_path/u_rx_framer/se0_run [4]),
    .Y(\u_rx_path/u_rx_framer/_151_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_443_  (.A(\u_rx_path/u_rx_framer/se0_run [1]),
    .B(\u_rx_path/u_rx_framer/se0_run [0]),
    .C(\u_rx_path/u_rx_framer/se0_run [2]),
    .D(\u_rx_path/u_rx_framer/se0_run [3]),
    .Y(\u_rx_path/u_rx_framer/_152_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_444_  (.A(\u_rx_path/u_rx_framer/_151_ ),
    .B(\u_rx_path/u_rx_framer/_148_ ),
    .C(\u_rx_path/u_rx_framer/_152_ ),
    .Y(\u_rx_path/u_rx_framer/_153_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_445_  (.A(\u_rx_path/u_rx_framer/se0_run [7]),
    .B(\u_rx_path/u_rx_framer/se0_run [8]),
    .C(\u_rx_path/u_rx_framer/se0_run [9]),
    .D(\u_rx_path/u_rx_framer/_153_ ),
    .X(\u_rx_path/u_rx_framer/_154_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_446_  (.A(\u_rx_path/u_rx_framer/se0_run [10]),
    .B(\u_rx_path/u_rx_framer/se0_run [11]),
    .C(\u_rx_path/u_rx_framer/_154_ ),
    .X(\u_rx_path/u_rx_framer/_155_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_447_  (.A(\u_rx_path/u_rx_framer/se0_run [12]),
    .B(\u_rx_path/u_rx_framer/se0_run [13]),
    .C(\u_rx_path/u_rx_framer/se0_run [14]),
    .D(\u_rx_path/u_rx_framer/_155_ ),
    .X(\u_rx_path/u_rx_framer/_156_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_448_  (.A(\u_rx_path/u_rx_framer/se0_run [15]),
    .B(\u_rx_path/u_rx_framer/se0_run [16]),
    .C(\u_rx_path/u_rx_framer/se0_run [17]),
    .D(\u_rx_path/u_rx_framer/_156_ ),
    .X(\u_rx_path/u_rx_framer/_157_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_framer/_449_  (.A(\u_rx_path/u_rx_framer/se0_run [18]),
    .B(\u_rx_path/u_rx_framer/_157_ ),
    .X(\u_rx_path/u_rx_framer/_158_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_450_  (.A(\u_rx_path/u_rx_framer/se0_run [19]),
    .B(\u_rx_path/u_rx_framer/_158_ ),
    .Y(\u_rx_path/u_rx_framer/_159_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_452_  (.A(\u_rx_path/u_rx_framer/se0_run [15]),
    .B(\u_rx_path/u_rx_framer/_156_ ),
    .Y(\u_rx_path/u_rx_framer/_161_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_453_  (.A(\u_rx_path/dp_sync ),
    .B(\u_rx_path/dm_sync ),
    .X(\u_rx_path/u_rx_framer/_162_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_456_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_161_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_003_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_457_  (.A1(\u_rx_path/u_rx_framer/se0_run [12]),
    .A2(\u_rx_path/u_rx_framer/se0_run [13]),
    .A3(\u_rx_path/u_rx_framer/_155_ ),
    .B1(\u_rx_path/u_rx_framer/se0_run [14]),
    .Y(\u_rx_path/u_rx_framer/_165_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_458_  (.A(\u_rx_path/u_rx_framer/_156_ ),
    .B(\u_rx_path/u_rx_framer/_165_ ),
    .X(\u_rx_path/u_rx_framer/_166_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_459_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_166_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_004_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_460_  (.A(\u_rx_path/u_rx_framer/se0_run [12]),
    .B(\u_rx_path/u_rx_framer/_155_ ),
    .Y(\u_rx_path/u_rx_framer/_167_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_461_  (.A(\u_rx_path/u_rx_framer/se0_run [13]),
    .B(\u_rx_path/u_rx_framer/_167_ ),
    .X(\u_rx_path/u_rx_framer/_168_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_462_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_168_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_005_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_463_  (.A(\u_rx_path/u_rx_framer/se0_run [12]),
    .B(\u_rx_path/u_rx_framer/_155_ ),
    .Y(\u_rx_path/u_rx_framer/_169_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_464_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_169_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_006_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_465_  (.A1(\u_rx_path/u_rx_framer/se0_run [10]),
    .A2(\u_rx_path/u_rx_framer/_154_ ),
    .B1(\u_rx_path/u_rx_framer/se0_run [11]),
    .Y(\u_rx_path/u_rx_framer/_170_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_466_  (.A(\u_rx_path/u_rx_framer/_155_ ),
    .B(\u_rx_path/u_rx_framer/_170_ ),
    .X(\u_rx_path/u_rx_framer/_171_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_467_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_171_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_007_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_468_  (.A(\u_rx_path/u_rx_framer/se0_run [10]),
    .B(\u_rx_path/u_rx_framer/_154_ ),
    .Y(\u_rx_path/u_rx_framer/_172_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_469_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_172_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_008_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_470_  (.A(\u_rx_path/u_rx_framer/se0_run [7]),
    .B(\u_rx_path/u_rx_framer/se0_run [8]),
    .C(\u_rx_path/u_rx_framer/_153_ ),
    .X(\u_rx_path/u_rx_framer/_173_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_471_  (.A(\u_rx_path/u_rx_framer/se0_run [9]),
    .B(\u_rx_path/u_rx_framer/_173_ ),
    .Y(\u_rx_path/u_rx_framer/_174_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_472_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_174_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_009_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_473_  (.A1(\u_rx_path/u_rx_framer/se0_run [7]),
    .A2(\u_rx_path/u_rx_framer/_153_ ),
    .B1(\u_rx_path/u_rx_framer/se0_run [8]),
    .Y(\u_rx_path/u_rx_framer/_175_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_474_  (.A(\u_rx_path/u_rx_framer/_173_ ),
    .B(\u_rx_path/u_rx_framer/_175_ ),
    .X(\u_rx_path/u_rx_framer/_176_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_476_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_176_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_010_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_477_  (.A(\u_rx_path/u_rx_framer/se0_run [7]),
    .B(\u_rx_path/u_rx_framer/_153_ ),
    .Y(\u_rx_path/u_rx_framer/_178_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_478_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_178_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_011_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_479_  (.A(\u_rx_path/u_rx_framer/_151_ ),
    .B(\u_rx_path/u_rx_framer/_152_ ),
    .Y(\u_rx_path/u_rx_framer/_179_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_480_  (.A(\u_rx_path/u_rx_framer/se0_run [5]),
    .B(\u_rx_path/u_rx_framer/_179_ ),
    .Y(\u_rx_path/u_rx_framer/_180_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_481_  (.A(\u_rx_path/u_rx_framer/se0_run [6]),
    .B(\u_rx_path/u_rx_framer/_180_ ),
    .X(\u_rx_path/u_rx_framer/_181_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_482_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_181_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_012_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_483_  (.A(\u_rx_path/u_rx_framer/se0_run [5]),
    .B(\u_rx_path/u_rx_framer/_179_ ),
    .Y(\u_rx_path/u_rx_framer/_182_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_484_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_182_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_013_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_485_  (.A(\u_rx_path/u_rx_framer/_151_ ),
    .B(\u_rx_path/u_rx_framer/_152_ ),
    .Y(\u_rx_path/u_rx_framer/_183_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_486_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_183_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_014_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_487_  (.A(\u_rx_path/u_rx_framer/se0_run [1]),
    .B(\u_rx_path/u_rx_framer/se0_run [0]),
    .C(\u_rx_path/u_rx_framer/se0_run [2]),
    .X(\u_rx_path/u_rx_framer/_184_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_488_  (.A(\u_rx_path/u_rx_framer/se0_run [3]),
    .B(\u_rx_path/u_rx_framer/_184_ ),
    .Y(\u_rx_path/u_rx_framer/_185_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_489_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_185_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_015_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_490_  (.A1(\u_rx_path/u_rx_framer/se0_run [1]),
    .A2(\u_rx_path/u_rx_framer/se0_run [0]),
    .B1(\u_rx_path/u_rx_framer/se0_run [2]),
    .Y(\u_rx_path/u_rx_framer/_186_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_491_  (.A(\u_rx_path/u_rx_framer/_184_ ),
    .B(\u_rx_path/u_rx_framer/_186_ ),
    .X(\u_rx_path/u_rx_framer/_187_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_492_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_187_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_016_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_493_  (.A(\u_rx_path/u_rx_framer/se0_run [1]),
    .B(\u_rx_path/u_rx_framer/se0_run [0]),
    .Y(\u_rx_path/u_rx_framer/_188_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_494_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_188_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_017_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_495_  (.A1(\u_rx_path/u_rx_framer/se0_run [0]),
    .A2(\u_rx_path/u_rx_framer/_159_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_018_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_framer/_496_  (.A_N(\u_rx_path/net41 ),
    .B(\u_rx_path/bit_valid ),
    .Y(\u_rx_path/u_rx_framer/_189_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_497_  (.A(\u_rx_path/u_rx_framer/sync_shreg [0]),
    .B(\u_rx_path/u_rx_framer/_189_ ),
    .Y(\u_rx_path/u_rx_framer/_190_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_498_  (.A(\u_rx_path/u_rx_framer/sync_shreg [5]),
    .B(\u_rx_path/u_rx_framer/sync_shreg [6]),
    .C(\u_rx_path/u_rx_framer/sync_shreg [4]),
    .D(\u_rx_path/u_rx_framer/sync_shreg [3]),
    .Y(\u_rx_path/u_rx_framer/_191_ ));
 sky130_fd_sc_hd__nor4b_1 \u_rx_path/u_rx_framer/_500_  (.A(\u_rx_path/u_rx_framer/sync_hold ),
    .B(\u_rx_path/u_rx_framer/sync_shreg [2]),
    .C(\u_rx_path/u_rx_framer/sync_shreg [1]),
    .D_N(\u_rx_path/out_bit ),
    .Y(\u_rx_path/u_rx_framer/_193_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_501_  (.A(\u_rx_path/u_rx_framer/_190_ ),
    .B(\u_rx_path/u_rx_framer/_191_ ),
    .C(\u_rx_path/u_rx_framer/_193_ ),
    .X(\u_rx_path/u_rx_framer/_194_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_502_  (.A(\u_rx_path/u_rx_framer/_190_ ),
    .B(\u_rx_path/u_rx_framer/_191_ ),
    .C(\u_rx_path/u_rx_framer/_193_ ),
    .Y(\u_rx_path/u_rx_framer/_195_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_framer/_503_  (.A(\u_rx_path/net41 ),
    .B(\u_rx_path/u_rx_framer/_128_ ),
    .X(\u_rx_path/u_rx_framer/_196_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_504_  (.A1(\u_rx_path/u_rx_framer/_130_ ),
    .A2(\u_rx_path/u_rx_framer/_195_ ),
    .B1(\u_rx_path/u_rx_framer/_196_ ),
    .Y(\u_rx_path/u_rx_framer/_197_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_505_  (.A(\u_rx_path/u_rx_framer/bit_count [0]),
    .B(\u_rx_path/u_rx_framer/_197_ ),
    .Y(\u_rx_path/u_rx_framer/_198_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_506_  (.A(\u_rx_path/u_rx_framer/bit_count [1]),
    .B(\u_rx_path/u_rx_framer/_198_ ),
    .X(\u_rx_path/u_rx_framer/_199_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_507_  (.A(\u_rx_path/u_rx_framer/_194_ ),
    .B(\u_rx_path/u_rx_framer/_199_ ),
    .Y(\u_rx_path/u_rx_framer/_019_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_508_  (.A(\u_rx_path/u_rx_framer/_128_ ),
    .B(\u_rx_path/u_rx_framer/_130_ ),
    .Y(\u_rx_path/u_rx_framer/_200_ ));
 sky130_fd_sc_hd__o21a_1 \u_rx_path/u_rx_framer/_509_  (.A1(\u_rx_path/u_rx_framer/bit_count [0]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_198_ ),
    .X(\u_rx_path/u_rx_framer/_020_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_510_  (.A(\u_rx_path/u_rx_framer/j_run [14]),
    .Y(\u_rx_path/u_rx_framer/_201_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_511_  (.A(\u_rx_path/u_rx_framer/j_run [15]),
    .Y(\u_rx_path/u_rx_framer/_202_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_512_  (.A(\u_rx_path/u_rx_framer/j_run [10]),
    .Y(\u_rx_path/u_rx_framer/_203_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_513_  (.A(\u_rx_path/u_rx_framer/j_run [11]),
    .Y(\u_rx_path/u_rx_framer/_204_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_514_  (.A(\u_rx_path/u_rx_framer/j_run [7]),
    .B(\u_rx_path/u_rx_framer/j_run [8]),
    .C(\u_rx_path/u_rx_framer/j_run [9]),
    .Y(\u_rx_path/u_rx_framer/_205_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_515_  (.A(\u_rx_path/u_rx_framer/j_run [1]),
    .B(\u_rx_path/u_rx_framer/j_run [0]),
    .C(\u_rx_path/u_rx_framer/j_run [2]),
    .D(\u_rx_path/u_rx_framer/j_run [3]),
    .X(\u_rx_path/u_rx_framer/_206_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_516_  (.A(\u_rx_path/u_rx_framer/j_run [4]),
    .B(\u_rx_path/u_rx_framer/j_run [5]),
    .C(\u_rx_path/u_rx_framer/j_run [6]),
    .D(\u_rx_path/u_rx_framer/_206_ ),
    .Y(\u_rx_path/u_rx_framer/_207_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_517_  (.A(\u_rx_path/u_rx_framer/_203_ ),
    .B(\u_rx_path/u_rx_framer/_204_ ),
    .C(\u_rx_path/u_rx_framer/_205_ ),
    .D(\u_rx_path/u_rx_framer/_207_ ),
    .Y(\u_rx_path/u_rx_framer/_208_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_518_  (.A(\u_rx_path/u_rx_framer/j_run [12]),
    .B(\u_rx_path/u_rx_framer/j_run [13]),
    .C(\u_rx_path/u_rx_framer/net31 ),
    .Y(\u_rx_path/u_rx_framer/_209_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_519_  (.A(\u_rx_path/u_rx_framer/_201_ ),
    .B(\u_rx_path/u_rx_framer/_202_ ),
    .C(\u_rx_path/u_rx_framer/_209_ ),
    .Y(\u_rx_path/u_rx_framer/_210_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_520_  (.A(\u_rx_path/u_rx_framer/j_run [16]),
    .B(\u_rx_path/u_rx_framer/_210_ ),
    .Y(\u_rx_path/u_rx_framer/_211_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_521_  (.A(\u_rx_path/u_rx_framer/_135_ ),
    .B(\u_rx_path/u_rx_framer/_211_ ),
    .Y(\u_rx_path/u_rx_framer/_212_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_framer/_522_  (.A_N(\u_rx_path/dm_sync ),
    .B(\u_rx_path/dp_sync ),
    .Y(\u_rx_path/u_rx_framer/_213_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_524_  (.A(\u_rx_path/u_rx_framer/_137_ ),
    .B(\u_rx_path/u_rx_framer/_207_ ),
    .Y(\u_rx_path/u_rx_framer/_215_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_525_  (.A(\u_rx_path/u_rx_framer/j_run [11]),
    .B(\u_rx_path/u_rx_framer/j_run [12]),
    .C(\u_rx_path/u_rx_framer/j_run [13]),
    .D(\u_rx_path/u_rx_framer/_215_ ),
    .Y(\u_rx_path/u_rx_framer/_216_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_526_  (.A(\u_rx_path/u_rx_framer/_201_ ),
    .B(\u_rx_path/u_rx_framer/_216_ ),
    .Y(\u_rx_path/u_rx_framer/_217_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_527_  (.A(\u_rx_path/u_rx_framer/j_run [15]),
    .B(\u_rx_path/u_rx_framer/j_run [16]),
    .C(\u_rx_path/u_rx_framer/_217_ ),
    .X(\u_rx_path/u_rx_framer/_218_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_528_  (.A1(\u_rx_path/u_rx_framer/j_run [17]),
    .A2(\u_rx_path/u_rx_framer/_218_ ),
    .B1(\u_rx_path/u_rx_framer/j_run [18]),
    .Y(\u_rx_path/u_rx_framer/_219_ ));
 sky130_fd_sc_hd__a211oi_1 \u_rx_path/u_rx_framer/_529_  (.A1(\u_rx_path/u_rx_framer/_141_ ),
    .A2(\u_rx_path/u_rx_framer/_212_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .C1(\u_rx_path/u_rx_framer/_219_ ),
    .Y(\u_rx_path/u_rx_framer/_021_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_530_  (.A(\u_rx_path/u_rx_framer/j_run [17]),
    .B(\u_rx_path/u_rx_framer/_211_ ),
    .X(\u_rx_path/u_rx_framer/_220_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_531_  (.A(\u_rx_path/u_rx_framer/j_run [17]),
    .B(\u_rx_path/u_rx_framer/j_run [18]),
    .C(\u_rx_path/u_rx_framer/j_run [19]),
    .D(\u_rx_path/u_rx_framer/_218_ ),
    .Y(\u_rx_path/u_rx_framer/_221_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_533_  (.A1(\u_rx_path/u_rx_framer/_220_ ),
    .A2(\u_rx_path/u_rx_framer/_221_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_022_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_534_  (.A(\u_rx_path/u_rx_framer/j_run [16]),
    .B(\u_rx_path/u_rx_framer/_210_ ),
    .Y(\u_rx_path/u_rx_framer/_223_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_535_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_223_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_023_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_536_  (.A1(\u_rx_path/u_rx_framer/j_run [15]),
    .A2(\u_rx_path/u_rx_framer/_217_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_224_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_537_  (.A1(\u_rx_path/u_rx_framer/j_run [15]),
    .A2(\u_rx_path/u_rx_framer/_217_ ),
    .B1(\u_rx_path/u_rx_framer/_224_ ),
    .Y(\u_rx_path/u_rx_framer/_225_ ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_rx_framer/_538_  (.A(\u_rx_path/dm_sync ),
    .B_N(\u_rx_path/dp_sync ),
    .Y(\u_rx_path/u_rx_framer/_226_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_539_  (.A(\u_rx_path/u_rx_framer/j_run [19]),
    .B(\u_rx_path/u_rx_framer/_226_ ),
    .C(\u_rx_path/u_rx_framer/_212_ ),
    .Y(\u_rx_path/u_rx_framer/_227_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_540_  (.A(\u_rx_path/u_rx_framer/_225_ ),
    .B(\u_rx_path/u_rx_framer/_227_ ),
    .Y(\u_rx_path/u_rx_framer/_024_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_542_  (.A(\u_rx_path/net40 ),
    .B(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_229_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_543_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [4]),
    .B(\u_rx_path/u_rx_framer/_229_ ),
    .Y(\u_rx_path/u_rx_framer/_230_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_544_  (.A(\u_rx_path/dp_sync ),
    .B(\u_rx_path/dm_sync ),
    .Y(\u_rx_path/u_rx_framer/_231_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_545_  (.A(\u_rx_path/net40 ),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [4]),
    .C(\u_rx_path/u_rx_framer/_231_ ),
    .Y(\u_rx_path/u_rx_framer/_232_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_546_  (.A(\u_rx_path/u_rx_framer/_230_ ),
    .B(\u_rx_path/u_rx_framer/_232_ ),
    .Y(\u_rx_path/u_rx_framer/_025_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_547_  (.A(\u_rx_path/rx_error_144 ),
    .B(\u_rx_path/u_rx_framer/_196_ ),
    .Y(\u_rx_path/u_rx_framer/_233_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_548_  (.A(\u_rx_path/u_rx_framer/_194_ ),
    .B(\u_rx_path/u_rx_framer/_233_ ),
    .Y(\u_rx_path/u_rx_framer/_026_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_549_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [1]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [0]),
    .C(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [2]),
    .Y(\u_rx_path/u_rx_framer/_234_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_550_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [3]),
    .B(\u_rx_path/u_rx_framer/_231_ ),
    .Y(\u_rx_path/u_rx_framer/_235_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_551_  (.A(\u_rx_path/u_rx_framer/_234_ ),
    .B(\u_rx_path/u_rx_framer/_235_ ),
    .Y(\u_rx_path/u_rx_framer/_236_ ));
 sky130_fd_sc_hd__a21o_1 \u_rx_path/u_rx_framer/_552_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [4]),
    .A2(\u_rx_path/u_rx_framer/_231_ ),
    .B1(\u_rx_path/u_rx_framer/_236_ ),
    .X(\u_rx_path/u_rx_framer/_027_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_553_  (.A(\u_rx_path/u_rx_framer/active_cycles [14]),
    .B(\u_rx_path/u_rx_framer/active_cycles [15]),
    .Y(\u_rx_path/u_rx_framer/_237_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_554_  (.A(\u_rx_path/u_rx_framer/active_cycles [12]),
    .B(\u_rx_path/u_rx_framer/active_cycles [13]),
    .C(\u_rx_path/u_rx_framer/active_cycles [16]),
    .Y(\u_rx_path/u_rx_framer/_238_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_555_  (.A(\u_rx_path/u_rx_framer/_237_ ),
    .B(\u_rx_path/u_rx_framer/_238_ ),
    .Y(\u_rx_path/u_rx_framer/_239_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_556_  (.A(\u_rx_path/u_rx_framer/active_cycles [6]),
    .B(\u_rx_path/u_rx_framer/active_cycles [7]),
    .C(\u_rx_path/u_rx_framer/active_cycles [8]),
    .D(\u_rx_path/u_rx_framer/active_cycles [9]),
    .Y(\u_rx_path/u_rx_framer/_240_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_557_  (.A(\u_rx_path/u_rx_framer/active_cycles [3]),
    .B(\u_rx_path/u_rx_framer/active_cycles [4]),
    .Y(\u_rx_path/u_rx_framer/_241_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_558_  (.A(\u_rx_path/u_rx_framer/active_cycles [1]),
    .B(\u_rx_path/u_rx_framer/active_cycles [0]),
    .C(\u_rx_path/u_rx_framer/active_cycles [2]),
    .D(\u_rx_path/u_rx_framer/active_cycles [5]),
    .Y(\u_rx_path/u_rx_framer/_242_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_559_  (.A(\u_rx_path/rx_active_144 ),
    .B(\u_rx_path/u_rx_framer/active_cycles [10]),
    .C(\u_rx_path/u_rx_framer/active_cycles [11]),
    .Y(\u_rx_path/u_rx_framer/_243_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_560_  (.A(\u_rx_path/u_rx_framer/_240_ ),
    .B(\u_rx_path/u_rx_framer/_241_ ),
    .C(\u_rx_path/u_rx_framer/_242_ ),
    .D(\u_rx_path/u_rx_framer/_243_ ),
    .Y(\u_rx_path/u_rx_framer/_244_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_561_  (.A(\u_rx_path/u_rx_framer/active_cycles [17]),
    .B(\u_rx_path/u_rx_framer/_239_ ),
    .C(\u_rx_path/u_rx_framer/_244_ ),
    .X(\u_rx_path/u_rx_framer/_245_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_562_  (.A(\u_rx_path/u_rx_framer/active_cycles [18]),
    .B(\u_rx_path/u_rx_framer/active_cycles [19]),
    .C(\u_rx_path/u_rx_framer/_245_ ),
    .X(\u_rx_path/u_rx_framer/_246_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_563_  (.A(\u_rx_path/u_rx_framer/active_cycles [20]),
    .B(\u_rx_path/u_rx_framer/active_cycles [21]),
    .C(\u_rx_path/u_rx_framer/active_cycles [22]),
    .D(\u_rx_path/u_rx_framer/_246_ ),
    .X(\u_rx_path/u_rx_framer/_247_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_564_  (.A(\u_rx_path/u_rx_framer/active_cycles [23]),
    .B(\u_rx_path/u_rx_framer/active_cycles [24]),
    .C(\u_rx_path/u_rx_framer/active_cycles [25]),
    .D(\u_rx_path/u_rx_framer/_247_ ),
    .X(\u_rx_path/u_rx_framer/_248_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_565_  (.A(\u_rx_path/u_rx_framer/active_cycles [26]),
    .B(\u_rx_path/u_rx_framer/active_cycles [27]),
    .C(\u_rx_path/u_rx_framer/active_cycles [28]),
    .D(\u_rx_path/u_rx_framer/_248_ ),
    .X(\u_rx_path/u_rx_framer/_249_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_566_  (.A(\u_rx_path/u_rx_framer/active_cycles [31]),
    .Y(\u_rx_path/u_rx_framer/_250_ ));
 sky130_fd_sc_hd__a31o_2 \u_rx_path/u_rx_framer/_567_  (.A1(\u_rx_path/u_rx_framer/active_cycles [29]),
    .A2(\u_rx_path/u_rx_framer/active_cycles [30]),
    .A3(\u_rx_path/u_rx_framer/_249_ ),
    .B1(\u_rx_path/u_rx_framer/_250_ ),
    .X(\u_rx_path/u_rx_framer/_251_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_568_  (.A(\u_rx_path/u_rx_framer/active_cycles [29]),
    .B(\u_rx_path/u_rx_framer/active_cycles [30]),
    .C(\u_rx_path/u_rx_framer/_250_ ),
    .D(\u_rx_path/u_rx_framer/_249_ ),
    .Y(\u_rx_path/u_rx_framer/_252_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_569_  (.A(\u_rx_path/u_rx_framer/_190_ ),
    .B(\u_rx_path/u_rx_framer/_191_ ),
    .C(\u_rx_path/u_rx_framer/_193_ ),
    .X(\u_rx_path/u_rx_framer/_253_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_571_  (.A1(\u_rx_path/u_rx_framer/_251_ ),
    .A2(\u_rx_path/u_rx_framer/_252_ ),
    .B1(\u_rx_path/u_rx_framer/net30 ),
    .Y(\u_rx_path/u_rx_framer/_028_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_572_  (.A(\u_rx_path/out_bit ),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_255_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_573_  (.A(\u_rx_path/rx_byte_144 [7]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_256_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_574_  (.A(\u_rx_path/u_rx_framer/_255_ ),
    .B(\u_rx_path/u_rx_framer/_256_ ),
    .Y(\u_rx_path/u_rx_framer/_029_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_575_  (.A(\u_rx_path/u_rx_framer/_201_ ),
    .B(\u_rx_path/u_rx_framer/_216_ ),
    .Y(\u_rx_path/u_rx_framer/_257_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_576_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_257_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_030_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_577_  (.A(\u_rx_path/u_rx_framer/j_run [12]),
    .B(\u_rx_path/u_rx_framer/net31 ),
    .Y(\u_rx_path/u_rx_framer/_258_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_578_  (.A(\u_rx_path/u_rx_framer/j_run [13]),
    .B(\u_rx_path/u_rx_framer/_258_ ),
    .X(\u_rx_path/u_rx_framer/_259_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_579_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_259_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_031_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_580_  (.A(\u_rx_path/u_rx_framer/j_run [12]),
    .B(\u_rx_path/u_rx_framer/net31 ),
    .Y(\u_rx_path/u_rx_framer/_260_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_581_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_260_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_032_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_582_  (.A(\u_rx_path/u_rx_framer/j_run [11]),
    .B(\u_rx_path/u_rx_framer/_215_ ),
    .Y(\u_rx_path/u_rx_framer/_261_ ));
 sky130_fd_sc_hd__or3_1 \u_rx_path/u_rx_framer/_583_  (.A(\u_rx_path/u_rx_framer/net31 ),
    .B(\u_rx_path/u_rx_framer/net38 ),
    .C(\u_rx_path/u_rx_framer/_261_ ),
    .X(\u_rx_path/u_rx_framer/_262_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_584_  (.A(\u_rx_path/u_rx_framer/_227_ ),
    .B(\u_rx_path/u_rx_framer/_262_ ),
    .Y(\u_rx_path/u_rx_framer/_033_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_585_  (.A(\u_rx_path/u_rx_framer/_205_ ),
    .B(\u_rx_path/u_rx_framer/_207_ ),
    .Y(\u_rx_path/u_rx_framer/_263_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_586_  (.A(\u_rx_path/u_rx_framer/j_run [10]),
    .B(\u_rx_path/u_rx_framer/_263_ ),
    .Y(\u_rx_path/u_rx_framer/_264_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_587_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_264_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_034_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_framer/_588_  (.A(\u_rx_path/u_rx_framer/j_run [4]),
    .B(\u_rx_path/u_rx_framer/_206_ ),
    .X(\u_rx_path/u_rx_framer/_265_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_589_  (.A(\u_rx_path/u_rx_framer/j_run [5]),
    .B(\u_rx_path/u_rx_framer/j_run [6]),
    .C(\u_rx_path/u_rx_framer/_265_ ),
    .X(\u_rx_path/u_rx_framer/_266_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_590_  (.A1(\u_rx_path/u_rx_framer/j_run [7]),
    .A2(\u_rx_path/u_rx_framer/j_run [8]),
    .A3(\u_rx_path/u_rx_framer/_266_ ),
    .B1(\u_rx_path/u_rx_framer/j_run [9]),
    .Y(\u_rx_path/u_rx_framer/_267_ ));
 sky130_fd_sc_hd__o31ai_1 \u_rx_path/u_rx_framer/_591_  (.A1(\u_rx_path/u_rx_framer/_263_ ),
    .A2(\u_rx_path/u_rx_framer/net38 ),
    .A3(\u_rx_path/u_rx_framer/_267_ ),
    .B1(\u_rx_path/u_rx_framer/_227_ ),
    .Y(\u_rx_path/u_rx_framer/_035_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_592_  (.A(\u_rx_path/u_rx_framer/j_run [7]),
    .B(\u_rx_path/u_rx_framer/_266_ ),
    .Y(\u_rx_path/u_rx_framer/_268_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_593_  (.A(\u_rx_path/u_rx_framer/j_run [8]),
    .B(\u_rx_path/u_rx_framer/_268_ ),
    .X(\u_rx_path/u_rx_framer/_269_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_594_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_269_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_036_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_595_  (.A(\u_rx_path/u_rx_framer/j_run [7]),
    .B(\u_rx_path/u_rx_framer/_207_ ),
    .X(\u_rx_path/u_rx_framer/_270_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_596_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_270_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_037_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_597_  (.A(\u_rx_path/u_rx_framer/j_run [5]),
    .B(\u_rx_path/u_rx_framer/_265_ ),
    .Y(\u_rx_path/u_rx_framer/_271_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_598_  (.A(\u_rx_path/u_rx_framer/j_run [6]),
    .B(\u_rx_path/u_rx_framer/_271_ ),
    .X(\u_rx_path/u_rx_framer/_272_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_599_  (.A1(\u_rx_path/u_rx_framer/_221_ ),
    .A2(\u_rx_path/u_rx_framer/_272_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_038_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_600_  (.A1(\u_rx_path/u_rx_framer/j_run [5]),
    .A2(\u_rx_path/u_rx_framer/_265_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_273_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_601_  (.A1(\u_rx_path/u_rx_framer/j_run [5]),
    .A2(\u_rx_path/u_rx_framer/_265_ ),
    .B1(\u_rx_path/u_rx_framer/_273_ ),
    .Y(\u_rx_path/u_rx_framer/_274_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_602_  (.A(\u_rx_path/u_rx_framer/_227_ ),
    .B(\u_rx_path/u_rx_framer/_274_ ),
    .Y(\u_rx_path/u_rx_framer/_039_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_603_  (.A(\u_rx_path/u_rx_framer/_265_ ),
    .B(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_275_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_604_  (.A1(\u_rx_path/u_rx_framer/j_run [4]),
    .A2(\u_rx_path/u_rx_framer/_206_ ),
    .B1(\u_rx_path/u_rx_framer/_275_ ),
    .Y(\u_rx_path/u_rx_framer/_276_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_605_  (.A(\u_rx_path/u_rx_framer/_227_ ),
    .B(\u_rx_path/u_rx_framer/_276_ ),
    .Y(\u_rx_path/u_rx_framer/_040_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_606_  (.A(\u_rx_path/u_rx_framer/j_run [1]),
    .B(\u_rx_path/u_rx_framer/j_run [0]),
    .C(\u_rx_path/u_rx_framer/j_run [2]),
    .X(\u_rx_path/u_rx_framer/_277_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_607_  (.A(\u_rx_path/u_rx_framer/_206_ ),
    .B(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_278_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_608_  (.A1(\u_rx_path/u_rx_framer/j_run [3]),
    .A2(\u_rx_path/u_rx_framer/_277_ ),
    .B1(\u_rx_path/u_rx_framer/_278_ ),
    .Y(\u_rx_path/u_rx_framer/_279_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_609_  (.A(\u_rx_path/u_rx_framer/_227_ ),
    .B(\u_rx_path/u_rx_framer/_279_ ),
    .Y(\u_rx_path/u_rx_framer/_041_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_610_  (.A1(\u_rx_path/u_rx_framer/j_run [1]),
    .A2(\u_rx_path/u_rx_framer/j_run [0]),
    .B1(\u_rx_path/u_rx_framer/j_run [2]),
    .Y(\u_rx_path/u_rx_framer/_280_ ));
 sky130_fd_sc_hd__or3_1 \u_rx_path/u_rx_framer/_611_  (.A(\u_rx_path/u_rx_framer/_277_ ),
    .B(\u_rx_path/u_rx_framer/net38 ),
    .C(\u_rx_path/u_rx_framer/_280_ ),
    .X(\u_rx_path/u_rx_framer/_281_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_612_  (.A(\u_rx_path/u_rx_framer/_227_ ),
    .B(\u_rx_path/u_rx_framer/_281_ ),
    .Y(\u_rx_path/u_rx_framer/_042_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_613_  (.A1(\u_rx_path/u_rx_framer/j_run [1]),
    .A2(\u_rx_path/u_rx_framer/j_run [0]),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_282_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_614_  (.A1(\u_rx_path/u_rx_framer/j_run [1]),
    .A2(\u_rx_path/u_rx_framer/j_run [0]),
    .B1(\u_rx_path/u_rx_framer/_282_ ),
    .Y(\u_rx_path/u_rx_framer/_283_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_615_  (.A(\u_rx_path/u_rx_framer/_227_ ),
    .B(\u_rx_path/u_rx_framer/_283_ ),
    .Y(\u_rx_path/u_rx_framer/_043_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_616_  (.A1(\u_rx_path/u_rx_framer/j_run [0]),
    .A2(\u_rx_path/u_rx_framer/_221_ ),
    .B1(\u_rx_path/u_rx_framer/net38 ),
    .Y(\u_rx_path/u_rx_framer/_044_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_617_  (.A(\u_rx_path/u_rx_framer/_253_ ),
    .B(\u_rx_path/u_rx_framer/net22 ),
    .Y(\u_rx_path/u_rx_framer/_284_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_618_  (.A1(\u_rx_path/u_rx_framer/byte_shreg [6]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [5]),
    .X(\u_rx_path/u_rx_framer/_045_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_619_  (.A1(\u_rx_path/u_rx_framer/byte_shreg [5]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [4]),
    .X(\u_rx_path/u_rx_framer/_046_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_620_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [4]),
    .Y(\u_rx_path/u_rx_framer/_285_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_621_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [1]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [0]),
    .C(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [2]),
    .X(\u_rx_path/u_rx_framer/_286_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_622_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [3]),
    .A2(\u_rx_path/u_rx_framer/_286_ ),
    .B1(\u_rx_path/u_rx_framer/_229_ ),
    .Y(\u_rx_path/u_rx_framer/_287_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_623_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [3]),
    .A2(\u_rx_path/u_rx_framer/_285_ ),
    .A3(\u_rx_path/u_rx_framer/_286_ ),
    .B1(\u_rx_path/u_rx_framer/_287_ ),
    .Y(\u_rx_path/u_rx_framer/_047_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_624_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [3]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [4]),
    .C(\u_rx_path/u_rx_framer/_286_ ),
    .Y(\u_rx_path/u_rx_framer/_288_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_625_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [1]),
    .A2(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [0]),
    .B1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [2]),
    .Y(\u_rx_path/u_rx_framer/_289_ ));
 sky130_fd_sc_hd__or2_2 \u_rx_path/u_rx_framer/_626_  (.A(\u_rx_path/u_rx_framer/_286_ ),
    .B(\u_rx_path/u_rx_framer/_289_ ),
    .X(\u_rx_path/u_rx_framer/_290_ ));
 sky130_fd_sc_hd__or3_1 \u_rx_path/u_rx_framer/_627_  (.A(\u_rx_path/dp_sync ),
    .B(\u_rx_path/dm_sync ),
    .C(\u_rx_path/net40 ),
    .X(\u_rx_path/u_rx_framer/_291_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_628_  (.A1(\u_rx_path/u_rx_framer/_288_ ),
    .A2(\u_rx_path/u_rx_framer/_290_ ),
    .B1(\u_rx_path/u_rx_framer/_291_ ),
    .Y(\u_rx_path/u_rx_framer/_048_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_629_  (.A1(\u_rx_path/u_rx_framer/sync_shreg [5]),
    .A2(\u_rx_path/u_rx_framer/_189_ ),
    .B1(\u_rx_path/u_rx_framer/sync_hold ),
    .Y(\u_rx_path/u_rx_framer/_292_ ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_rx_framer/_630_  (.A(\u_rx_path/net41 ),
    .B_N(\u_rx_path/bit_valid ),
    .Y(\u_rx_path/u_rx_framer/_293_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_631_  (.A(\u_rx_path/u_rx_framer/sync_shreg [4]),
    .B(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_294_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_632_  (.A(\u_rx_path/u_rx_framer/_292_ ),
    .B(\u_rx_path/u_rx_framer/_294_ ),
    .Y(\u_rx_path/u_rx_framer/_049_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_633_  (.A1(\u_rx_path/u_rx_framer/sync_shreg [4]),
    .A2(\u_rx_path/u_rx_framer/_189_ ),
    .B1(\u_rx_path/u_rx_framer/sync_hold ),
    .Y(\u_rx_path/u_rx_framer/_295_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_634_  (.A(\u_rx_path/u_rx_framer/sync_shreg [3]),
    .B(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_296_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_635_  (.A(\u_rx_path/u_rx_framer/_295_ ),
    .B(\u_rx_path/u_rx_framer/_296_ ),
    .Y(\u_rx_path/u_rx_framer/_050_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_636_  (.A(\u_rx_path/u_rx_framer/sync_hold ),
    .B(\u_rx_path/u_rx_framer/sync_shreg [2]),
    .C(\u_rx_path/u_rx_framer/_189_ ),
    .Y(\u_rx_path/u_rx_framer/_297_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_637_  (.A(\u_rx_path/u_rx_framer/sync_hold ),
    .B(\u_rx_path/u_rx_framer/sync_shreg [3]),
    .C(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_298_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_638_  (.A(\u_rx_path/u_rx_framer/_297_ ),
    .B(\u_rx_path/u_rx_framer/_298_ ),
    .Y(\u_rx_path/u_rx_framer/_051_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_639_  (.A1(\u_rx_path/u_rx_framer/sync_shreg [2]),
    .A2(\u_rx_path/u_rx_framer/_189_ ),
    .B1(\u_rx_path/u_rx_framer/sync_hold ),
    .Y(\u_rx_path/u_rx_framer/_299_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_640_  (.A(\u_rx_path/u_rx_framer/sync_shreg [1]),
    .B(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_300_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_641_  (.A(\u_rx_path/u_rx_framer/_299_ ),
    .B(\u_rx_path/u_rx_framer/_300_ ),
    .Y(\u_rx_path/u_rx_framer/_052_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_642_  (.A(\u_rx_path/u_rx_framer/sync_shreg [1]),
    .B(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_301_ ));
 sky130_fd_sc_hd__o21bai_1 \u_rx_path/u_rx_framer/_643_  (.A1(\u_rx_path/u_rx_framer/_190_ ),
    .A2(\u_rx_path/u_rx_framer/_301_ ),
    .B1_N(\u_rx_path/u_rx_framer/sync_hold ),
    .Y(\u_rx_path/u_rx_framer/_053_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_644_  (.A(\u_rx_path/out_bit ),
    .B(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_302_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_645_  (.A1(\u_rx_path/u_rx_framer/sync_shreg [0]),
    .A2(\u_rx_path/u_rx_framer/_189_ ),
    .B1(\u_rx_path/u_rx_framer/sync_hold ),
    .Y(\u_rx_path/u_rx_framer/_303_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_646_  (.A(\u_rx_path/u_rx_framer/_302_ ),
    .B(\u_rx_path/u_rx_framer/_303_ ),
    .Y(\u_rx_path/u_rx_framer/_054_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_647_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [1]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [0]),
    .Y(\u_rx_path/u_rx_framer/_304_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_648_  (.A1(\u_rx_path/u_rx_framer/_288_ ),
    .A2(\u_rx_path/u_rx_framer/_304_ ),
    .B1(\u_rx_path/u_rx_framer/_291_ ),
    .Y(\u_rx_path/u_rx_framer/_055_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_649_  (.A(\u_rx_path/u_rx_framer/byte_shreg [7]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_305_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_650_  (.A(\u_rx_path/rx_byte_144 [6]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_306_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_651_  (.A(\u_rx_path/u_rx_framer/_305_ ),
    .B(\u_rx_path/u_rx_framer/_306_ ),
    .Y(\u_rx_path/u_rx_framer/_056_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_652_  (.A(\u_rx_path/u_rx_framer/byte_shreg [6]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_307_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_653_  (.A(\u_rx_path/rx_byte_144 [5]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_308_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_654_  (.A(\u_rx_path/u_rx_framer/_307_ ),
    .B(\u_rx_path/u_rx_framer/_308_ ),
    .Y(\u_rx_path/u_rx_framer/_057_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_655_  (.A(\u_rx_path/u_rx_framer/byte_shreg [5]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_309_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_656_  (.A(\u_rx_path/rx_byte_144 [4]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_310_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_657_  (.A(\u_rx_path/u_rx_framer/_309_ ),
    .B(\u_rx_path/u_rx_framer/_310_ ),
    .Y(\u_rx_path/u_rx_framer/_058_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_658_  (.A(\u_rx_path/u_rx_framer/byte_shreg [4]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_311_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_659_  (.A(\u_rx_path/rx_byte_144 [3]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_312_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_660_  (.A(\u_rx_path/u_rx_framer/_311_ ),
    .B(\u_rx_path/u_rx_framer/_312_ ),
    .Y(\u_rx_path/u_rx_framer/_059_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_661_  (.A(\u_rx_path/u_rx_framer/byte_shreg [3]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_313_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_662_  (.A(\u_rx_path/rx_byte_144 [2]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_314_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_663_  (.A(\u_rx_path/u_rx_framer/_313_ ),
    .B(\u_rx_path/u_rx_framer/_314_ ),
    .Y(\u_rx_path/u_rx_framer/_060_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_664_  (.A(\u_rx_path/u_rx_framer/byte_shreg [2]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_315_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_665_  (.A(\u_rx_path/rx_byte_144 [1]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_316_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_666_  (.A(\u_rx_path/u_rx_framer/_315_ ),
    .B(\u_rx_path/u_rx_framer/_316_ ),
    .Y(\u_rx_path/u_rx_framer/_061_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_667_  (.A(\u_rx_path/u_rx_framer/byte_shreg [1]),
    .B(\u_rx_path/u_rx_framer/_001_ ),
    .Y(\u_rx_path/u_rx_framer/_317_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_668_  (.A(\u_rx_path/rx_byte_144 [0]),
    .B(\u_rx_path/u_rx_framer/_133_ ),
    .Y(\u_rx_path/u_rx_framer/_318_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_669_  (.A(\u_rx_path/u_rx_framer/_317_ ),
    .B(\u_rx_path/u_rx_framer/_318_ ),
    .Y(\u_rx_path/u_rx_framer/_062_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_670_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [0]),
    .A2(\u_rx_path/u_rx_framer/_288_ ),
    .B1(\u_rx_path/u_rx_framer/_291_ ),
    .Y(\u_rx_path/u_rx_framer/_063_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_671_  (.A1(\u_rx_path/u_rx_framer/byte_shreg [4]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [3]),
    .X(\u_rx_path/u_rx_framer/_064_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_framer/_672_  (.A(\u_rx_path/u_rx_framer/active_cycles [29]),
    .B(\u_rx_path/u_rx_framer/_249_ ),
    .X(\u_rx_path/u_rx_framer/_319_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_673_  (.A1(\u_rx_path/u_rx_framer/active_cycles [29]),
    .A2(\u_rx_path/u_rx_framer/_249_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [30]),
    .Y(\u_rx_path/u_rx_framer/_320_ ));
 sky130_fd_sc_hd__a211oi_1 \u_rx_path/u_rx_framer/_674_  (.A1(\u_rx_path/u_rx_framer/active_cycles [30]),
    .A2(\u_rx_path/u_rx_framer/_319_ ),
    .B1(\u_rx_path/u_rx_framer/_320_ ),
    .C1(\u_rx_path/u_rx_framer/net30 ),
    .Y(\u_rx_path/u_rx_framer/_065_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_675_  (.A(\u_rx_path/u_rx_framer/active_cycles [29]),
    .B(\u_rx_path/u_rx_framer/_249_ ),
    .Y(\u_rx_path/u_rx_framer/_321_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_676_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_319_ ),
    .C(\u_rx_path/u_rx_framer/_321_ ),
    .Y(\u_rx_path/u_rx_framer/_066_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_677_  (.A(\u_rx_path/u_rx_framer/active_cycles [26]),
    .B(\u_rx_path/u_rx_framer/active_cycles [27]),
    .C(\u_rx_path/u_rx_framer/_248_ ),
    .X(\u_rx_path/u_rx_framer/_322_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_678_  (.A(\u_rx_path/u_rx_framer/active_cycles [28]),
    .B(\u_rx_path/u_rx_framer/_322_ ),
    .Y(\u_rx_path/u_rx_framer/_323_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_679_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_249_ ),
    .C(\u_rx_path/u_rx_framer/_323_ ),
    .Y(\u_rx_path/u_rx_framer/_067_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_680_  (.A1(\u_rx_path/u_rx_framer/active_cycles [26]),
    .A2(\u_rx_path/u_rx_framer/_248_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [27]),
    .Y(\u_rx_path/u_rx_framer/_324_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_681_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_322_ ),
    .C(\u_rx_path/u_rx_framer/_324_ ),
    .Y(\u_rx_path/u_rx_framer/_068_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_682_  (.A(\u_rx_path/u_rx_framer/active_cycles [26]),
    .B(\u_rx_path/u_rx_framer/_248_ ),
    .Y(\u_rx_path/u_rx_framer/_325_ ));
 sky130_fd_sc_hd__a211oi_1 \u_rx_path/u_rx_framer/_683_  (.A1(\u_rx_path/u_rx_framer/active_cycles [26]),
    .A2(\u_rx_path/u_rx_framer/_248_ ),
    .B1(\u_rx_path/u_rx_framer/_325_ ),
    .C1(\u_rx_path/u_rx_framer/net30 ),
    .Y(\u_rx_path/u_rx_framer/_069_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_framer/_684_  (.A(\u_rx_path/u_rx_framer/active_cycles [23]),
    .B(\u_rx_path/u_rx_framer/_247_ ),
    .X(\u_rx_path/u_rx_framer/_326_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_685_  (.A1(\u_rx_path/u_rx_framer/active_cycles [24]),
    .A2(\u_rx_path/u_rx_framer/_326_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [25]),
    .Y(\u_rx_path/u_rx_framer/_327_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_686_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_248_ ),
    .C(\u_rx_path/u_rx_framer/_327_ ),
    .Y(\u_rx_path/u_rx_framer/_070_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_687_  (.A(\u_rx_path/u_rx_framer/active_cycles [24]),
    .B(\u_rx_path/u_rx_framer/_326_ ),
    .Y(\u_rx_path/u_rx_framer/_328_ ));
 sky130_fd_sc_hd__a211oi_1 \u_rx_path/u_rx_framer/_688_  (.A1(\u_rx_path/u_rx_framer/active_cycles [24]),
    .A2(\u_rx_path/u_rx_framer/_326_ ),
    .B1(\u_rx_path/u_rx_framer/_328_ ),
    .C1(\u_rx_path/u_rx_framer/net30 ),
    .Y(\u_rx_path/u_rx_framer/_071_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_689_  (.A(\u_rx_path/u_rx_framer/se0_run [6]),
    .B(\u_rx_path/u_rx_framer/se0_run [7]),
    .C(\u_rx_path/u_rx_framer/se0_run [8]),
    .D(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_edge_seen ),
    .Y(\u_rx_path/u_rx_framer/_329_ ));
 sky130_fd_sc_hd__nor4_1 \u_rx_path/u_rx_framer/_690_  (.A(\u_rx_path/u_rx_framer/se0_run [2]),
    .B(\u_rx_path/u_rx_framer/se0_run [3]),
    .C(\u_rx_path/u_rx_framer/se0_run [4]),
    .D(\u_rx_path/u_rx_framer/se0_run [5]),
    .Y(\u_rx_path/u_rx_framer/_330_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_691_  (.A(\u_rx_path/u_rx_framer/_145_ ),
    .B(\u_rx_path/u_rx_framer/_146_ ),
    .C(\u_rx_path/u_rx_framer/_329_ ),
    .D(\u_rx_path/u_rx_framer/_330_ ),
    .Y(\u_rx_path/u_rx_framer/_331_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_692_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [1]),
    .A2(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [0]),
    .B1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [2]),
    .Y(\u_rx_path/u_rx_framer/_332_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_693_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [2]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [1]),
    .Y(\u_rx_path/u_rx_framer/_333_ ));
 sky130_fd_sc_hd__nor4b_1 \u_rx_path/u_rx_framer/_694_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [3]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [4]),
    .C(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [3]),
    .D_N(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_edge_seen ),
    .Y(\u_rx_path/u_rx_framer/_334_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_695_  (.A(\u_rx_path/u_rx_framer/_285_ ),
    .B(\u_rx_path/u_rx_framer/_332_ ),
    .C(\u_rx_path/u_rx_framer/_333_ ),
    .D(\u_rx_path/u_rx_framer/_334_ ),
    .Y(\u_rx_path/u_rx_framer/_335_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_696_  (.A(\u_rx_path/u_rx_framer/_226_ ),
    .B(\u_rx_path/u_rx_framer/_331_ ),
    .C(\u_rx_path/u_rx_framer/_335_ ),
    .Y(\u_rx_path/u_rx_framer/_336_ ));
 sky130_fd_sc_hd__nand3b_1 \u_rx_path/u_rx_framer/_697_  (.A_N(\u_rx_path/bus_reset_144 ),
    .B(\u_rx_path/u_rx_framer/_336_ ),
    .C(\u_rx_path/net41 ),
    .Y(\u_rx_path/u_rx_framer/_337_ ));
 sky130_fd_sc_hd__o21bai_1 \u_rx_path/u_rx_framer/_698_  (.A1(\u_rx_path/u_rx_framer/_128_ ),
    .A2(\u_rx_path/u_rx_framer/_337_ ),
    .B1_N(\u_rx_path/u_rx_framer/_253_ ),
    .Y(\u_rx_path/u_rx_framer/_072_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_700_  (.A(\u_rx_path/u_rx_framer/active_cycles [23]),
    .B(\u_rx_path/u_rx_framer/_247_ ),
    .Y(\u_rx_path/u_rx_framer/_339_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_701_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_326_ ),
    .C(\u_rx_path/u_rx_framer/_339_ ),
    .Y(\u_rx_path/u_rx_framer/_073_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_702_  (.A(\u_rx_path/u_rx_framer/_240_ ),
    .B(\u_rx_path/u_rx_framer/_241_ ),
    .C(\u_rx_path/u_rx_framer/_242_ ),
    .Y(\u_rx_path/u_rx_framer/_340_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_703_  (.A(\u_rx_path/net41 ),
    .B(\u_rx_path/u_rx_framer/active_cycles [10]),
    .C(\u_rx_path/u_rx_framer/active_cycles [11]),
    .D(\u_rx_path/u_rx_framer/_340_ ),
    .X(\u_rx_path/u_rx_framer/_341_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_704_  (.A(\u_rx_path/u_rx_framer/active_cycles [12]),
    .B(\u_rx_path/u_rx_framer/active_cycles [13]),
    .C(\u_rx_path/u_rx_framer/active_cycles [14]),
    .D(\u_rx_path/u_rx_framer/_341_ ),
    .X(\u_rx_path/u_rx_framer/_342_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_705_  (.A(\u_rx_path/u_rx_framer/active_cycles [15]),
    .B(\u_rx_path/u_rx_framer/active_cycles [16]),
    .C(\u_rx_path/u_rx_framer/active_cycles [17]),
    .D(\u_rx_path/u_rx_framer/_342_ ),
    .X(\u_rx_path/u_rx_framer/_343_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_706_  (.A(\u_rx_path/u_rx_framer/active_cycles [18]),
    .B(\u_rx_path/u_rx_framer/active_cycles [19]),
    .C(\u_rx_path/u_rx_framer/active_cycles [20]),
    .D(\u_rx_path/u_rx_framer/_343_ ),
    .X(\u_rx_path/u_rx_framer/_344_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_707_  (.A1(\u_rx_path/u_rx_framer/active_cycles [21]),
    .A2(\u_rx_path/u_rx_framer/_344_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [22]),
    .Y(\u_rx_path/u_rx_framer/_345_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_708_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_247_ ),
    .C(\u_rx_path/u_rx_framer/_345_ ),
    .Y(\u_rx_path/u_rx_framer/_074_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_709_  (.A(\u_rx_path/u_rx_framer/sync_shreg [5]),
    .B(\u_rx_path/u_rx_framer/_293_ ),
    .Y(\u_rx_path/u_rx_framer/_346_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_710_  (.A1(\u_rx_path/u_rx_framer/sync_shreg [6]),
    .A2(\u_rx_path/u_rx_framer/_189_ ),
    .B1(\u_rx_path/u_rx_framer/sync_hold ),
    .Y(\u_rx_path/u_rx_framer/_347_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_711_  (.A(\u_rx_path/u_rx_framer/_346_ ),
    .B(\u_rx_path/u_rx_framer/_347_ ),
    .Y(\u_rx_path/u_rx_framer/_075_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_712_  (.A1(\u_rx_path/u_rx_framer/active_cycles [20]),
    .A2(\u_rx_path/u_rx_framer/active_cycles [21]),
    .A3(\u_rx_path/u_rx_framer/_246_ ),
    .B1(\u_rx_path/u_rx_framer/net30 ),
    .Y(\u_rx_path/u_rx_framer/_348_ ));
 sky130_fd_sc_hd__o21a_1 \u_rx_path/u_rx_framer/_713_  (.A1(\u_rx_path/u_rx_framer/active_cycles [21]),
    .A2(\u_rx_path/u_rx_framer/_344_ ),
    .B1(\u_rx_path/u_rx_framer/_348_ ),
    .X(\u_rx_path/u_rx_framer/_076_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_714_  (.A(\u_rx_path/net40 ),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_edge_seen ),
    .Y(\u_rx_path/u_rx_framer/_349_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_715_  (.A(\u_rx_path/u_rx_framer/_162_ ),
    .B(\u_rx_path/u_rx_framer/_349_ ),
    .Y(\u_rx_path/u_rx_framer/_077_ ));
 sky130_fd_sc_hd__o21a_1 \u_rx_path/u_rx_framer/_716_  (.A1(\u_rx_path/u_rx_framer/j_run [19]),
    .A2(\u_rx_path/u_rx_framer/_212_ ),
    .B1(\u_rx_path/u_rx_framer/_226_ ),
    .X(\u_rx_path/u_rx_framer/_078_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_718_  (.A1(\u_rx_path/u_rx_framer/active_cycles [20]),
    .A2(\u_rx_path/u_rx_framer/_246_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_351_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_719_  (.A(\u_rx_path/u_rx_framer/_344_ ),
    .B(\u_rx_path/u_rx_framer/_351_ ),
    .Y(\u_rx_path/u_rx_framer/_079_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_720_  (.A(\u_rx_path/u_rx_framer/active_cycles [17]),
    .B(\u_rx_path/u_rx_framer/active_cycles [18]),
    .C(\u_rx_path/u_rx_framer/_239_ ),
    .D(\u_rx_path/u_rx_framer/_341_ ),
    .X(\u_rx_path/u_rx_framer/_352_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_721_  (.A(\u_rx_path/u_rx_framer/active_cycles [19]),
    .B(\u_rx_path/u_rx_framer/_352_ ),
    .Y(\u_rx_path/u_rx_framer/_353_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_722_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_246_ ),
    .C(\u_rx_path/u_rx_framer/_353_ ),
    .Y(\u_rx_path/u_rx_framer/_080_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_723_  (.A1(\u_rx_path/u_rx_framer/active_cycles [18]),
    .A2(\u_rx_path/u_rx_framer/_245_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_354_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_724_  (.A(\u_rx_path/u_rx_framer/_352_ ),
    .B(\u_rx_path/u_rx_framer/_354_ ),
    .Y(\u_rx_path/u_rx_framer/_081_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_725_  (.A1(\u_rx_path/u_rx_framer/_239_ ),
    .A2(\u_rx_path/u_rx_framer/_244_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [17]),
    .Y(\u_rx_path/u_rx_framer/_355_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_726_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_245_ ),
    .C(\u_rx_path/u_rx_framer/_355_ ),
    .Y(\u_rx_path/u_rx_framer/_082_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_727_  (.A1(\u_rx_path/u_rx_framer/active_cycles [15]),
    .A2(\u_rx_path/u_rx_framer/_342_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [16]),
    .Y(\u_rx_path/u_rx_framer/_356_ ));
 sky130_fd_sc_hd__a21o_1 \u_rx_path/u_rx_framer/_728_  (.A1(\u_rx_path/u_rx_framer/_239_ ),
    .A2(\u_rx_path/u_rx_framer/_244_ ),
    .B1(\u_rx_path/u_rx_framer/net30 ),
    .X(\u_rx_path/u_rx_framer/_357_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_729_  (.A(\u_rx_path/u_rx_framer/_356_ ),
    .B(\u_rx_path/u_rx_framer/_357_ ),
    .Y(\u_rx_path/u_rx_framer/_083_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_730_  (.A1(\u_rx_path/u_rx_framer/active_cycles [15]),
    .A2(\u_rx_path/u_rx_framer/_342_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_358_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_731_  (.A1(\u_rx_path/u_rx_framer/active_cycles [15]),
    .A2(\u_rx_path/u_rx_framer/_342_ ),
    .B1(\u_rx_path/u_rx_framer/_358_ ),
    .Y(\u_rx_path/u_rx_framer/_084_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_732_  (.A(\u_rx_path/u_rx_framer/active_cycles [12]),
    .B(\u_rx_path/u_rx_framer/active_cycles [13]),
    .C(\u_rx_path/u_rx_framer/_341_ ),
    .X(\u_rx_path/u_rx_framer/_359_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_733_  (.A1(\u_rx_path/u_rx_framer/active_cycles [14]),
    .A2(\u_rx_path/u_rx_framer/_359_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_360_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_734_  (.A(\u_rx_path/u_rx_framer/_342_ ),
    .B(\u_rx_path/u_rx_framer/_360_ ),
    .Y(\u_rx_path/u_rx_framer/_085_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_735_  (.A1(\u_rx_path/u_rx_framer/active_cycles [12]),
    .A2(\u_rx_path/u_rx_framer/_244_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [13]),
    .Y(\u_rx_path/u_rx_framer/_361_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_736_  (.A(\u_rx_path/u_rx_framer/_194_ ),
    .B(\u_rx_path/u_rx_framer/_359_ ),
    .C(\u_rx_path/u_rx_framer/_361_ ),
    .Y(\u_rx_path/u_rx_framer/_086_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_737_  (.A1(\u_rx_path/u_rx_framer/active_cycles [12]),
    .A2(\u_rx_path/u_rx_framer/_341_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_362_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_738_  (.A1(\u_rx_path/u_rx_framer/active_cycles [12]),
    .A2(\u_rx_path/u_rx_framer/_341_ ),
    .B1(\u_rx_path/u_rx_framer/_362_ ),
    .Y(\u_rx_path/u_rx_framer/_087_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_framer/_739_  (.A_N(\u_rx_path/net41 ),
    .B(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_363_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_740_  (.A1(\u_rx_path/u_rx_framer/active_cycles [10]),
    .A2(\u_rx_path/u_rx_framer/_340_ ),
    .A3(\u_rx_path/u_rx_framer/_363_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [11]),
    .Y(\u_rx_path/u_rx_framer/_364_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_741_  (.A(\u_rx_path/u_rx_framer/_194_ ),
    .B(\u_rx_path/u_rx_framer/_341_ ),
    .C(\u_rx_path/u_rx_framer/_364_ ),
    .Y(\u_rx_path/u_rx_framer/_088_ ));
 sky130_fd_sc_hd__and4_1 \u_rx_path/u_rx_framer/_742_  (.A(\u_rx_path/net41 ),
    .B(\u_rx_path/u_rx_framer/active_cycles [1]),
    .C(\u_rx_path/u_rx_framer/active_cycles [0]),
    .D(\u_rx_path/u_rx_framer/active_cycles [2]),
    .X(\u_rx_path/u_rx_framer/_365_ ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_rx_framer/_743_  (.A(\u_rx_path/u_rx_framer/_241_ ),
    .B_N(\u_rx_path/u_rx_framer/_365_ ),
    .Y(\u_rx_path/u_rx_framer/_366_ ));
 sky130_fd_sc_hd__and2_1 \u_rx_path/u_rx_framer/_744_  (.A(\u_rx_path/u_rx_framer/active_cycles [5]),
    .B(\u_rx_path/u_rx_framer/_366_ ),
    .X(\u_rx_path/u_rx_framer/_367_ ));
 sky130_fd_sc_hd__nor2b_1 \u_rx_path/u_rx_framer/_745_  (.A(\u_rx_path/u_rx_framer/_240_ ),
    .B_N(\u_rx_path/u_rx_framer/_367_ ),
    .Y(\u_rx_path/u_rx_framer/_368_ ));
 sky130_fd_sc_hd__xnor2_1 \u_rx_path/u_rx_framer/_746_  (.A(\u_rx_path/u_rx_framer/active_cycles [10]),
    .B(\u_rx_path/u_rx_framer/_368_ ),
    .Y(\u_rx_path/u_rx_framer/_369_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_747_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_369_ ),
    .Y(\u_rx_path/u_rx_framer/_089_ ));
 sky130_fd_sc_hd__and3_1 \u_rx_path/u_rx_framer/_748_  (.A(\u_rx_path/u_rx_framer/active_cycles [6]),
    .B(\u_rx_path/u_rx_framer/active_cycles [7]),
    .C(\u_rx_path/u_rx_framer/_367_ ),
    .X(\u_rx_path/u_rx_framer/_370_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_749_  (.A1(\u_rx_path/u_rx_framer/active_cycles [8]),
    .A2(\u_rx_path/u_rx_framer/_370_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [9]),
    .Y(\u_rx_path/u_rx_framer/_371_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_750_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_368_ ),
    .C(\u_rx_path/u_rx_framer/_371_ ),
    .Y(\u_rx_path/u_rx_framer/_090_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_751_  (.A1(\u_rx_path/u_rx_framer/active_cycles [8]),
    .A2(\u_rx_path/u_rx_framer/_370_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_372_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_752_  (.A1(\u_rx_path/u_rx_framer/active_cycles [8]),
    .A2(\u_rx_path/u_rx_framer/_370_ ),
    .B1(\u_rx_path/u_rx_framer/_372_ ),
    .Y(\u_rx_path/u_rx_framer/_091_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_753_  (.A1(\u_rx_path/u_rx_framer/active_cycles [6]),
    .A2(\u_rx_path/u_rx_framer/_367_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [7]),
    .Y(\u_rx_path/u_rx_framer/_373_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_754_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_370_ ),
    .C(\u_rx_path/u_rx_framer/_373_ ),
    .Y(\u_rx_path/u_rx_framer/_092_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_755_  (.A1(\u_rx_path/u_rx_framer/active_cycles [6]),
    .A2(\u_rx_path/u_rx_framer/_367_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_374_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_756_  (.A1(\u_rx_path/u_rx_framer/active_cycles [6]),
    .A2(\u_rx_path/u_rx_framer/_367_ ),
    .B1(\u_rx_path/u_rx_framer/_374_ ),
    .Y(\u_rx_path/u_rx_framer/_093_ ));
 sky130_fd_sc_hd__o21a_1 \u_rx_path/u_rx_framer/_757_  (.A1(\u_rx_path/u_rx_framer/se0_run [19]),
    .A2(\u_rx_path/u_rx_framer/_158_ ),
    .B1(\u_rx_path/u_rx_framer/_231_ ),
    .X(\u_rx_path/u_rx_framer/_094_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_758_  (.A(\u_rx_path/u_rx_framer/active_cycles [5]),
    .B(\u_rx_path/u_rx_framer/_366_ ),
    .Y(\u_rx_path/u_rx_framer/_375_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_759_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_367_ ),
    .C(\u_rx_path/u_rx_framer/_375_ ),
    .Y(\u_rx_path/u_rx_framer/_095_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_760_  (.A1(\u_rx_path/u_rx_framer/active_cycles [3]),
    .A2(\u_rx_path/u_rx_framer/_365_ ),
    .B1(\u_rx_path/u_rx_framer/active_cycles [4]),
    .Y(\u_rx_path/u_rx_framer/_376_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_761_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_366_ ),
    .C(\u_rx_path/u_rx_framer/_376_ ),
    .Y(\u_rx_path/u_rx_framer/_096_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_762_  (.A1(\u_rx_path/u_rx_framer/active_cycles [3]),
    .A2(\u_rx_path/u_rx_framer/_365_ ),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_377_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_763_  (.A1(\u_rx_path/u_rx_framer/active_cycles [3]),
    .A2(\u_rx_path/u_rx_framer/_365_ ),
    .B1(\u_rx_path/u_rx_framer/_377_ ),
    .Y(\u_rx_path/u_rx_framer/_097_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_764_  (.A1(\u_rx_path/net41 ),
    .A2(\u_rx_path/u_rx_framer/active_cycles [1]),
    .A3(\u_rx_path/u_rx_framer/active_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/active_cycles [2]),
    .Y(\u_rx_path/u_rx_framer/_378_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_765_  (.A(\u_rx_path/u_rx_framer/net30 ),
    .B(\u_rx_path/u_rx_framer/_365_ ),
    .C(\u_rx_path/u_rx_framer/_378_ ),
    .Y(\u_rx_path/u_rx_framer/_098_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_766_  (.A1(\u_rx_path/net41 ),
    .A2(\u_rx_path/u_rx_framer/active_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/active_cycles [1]),
    .Y(\u_rx_path/u_rx_framer/_379_ ));
 sky130_fd_sc_hd__a311oi_1 \u_rx_path/u_rx_framer/_767_  (.A1(\u_rx_path/net41 ),
    .A2(\u_rx_path/u_rx_framer/active_cycles [1]),
    .A3(\u_rx_path/u_rx_framer/active_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/_194_ ),
    .C1(\u_rx_path/u_rx_framer/_379_ ),
    .Y(\u_rx_path/u_rx_framer/_099_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_768_  (.A1(\u_rx_path/net41 ),
    .A2(\u_rx_path/u_rx_framer/active_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/_195_ ),
    .Y(\u_rx_path/u_rx_framer/_380_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_769_  (.A1(\u_rx_path/net41 ),
    .A2(\u_rx_path/u_rx_framer/active_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/_380_ ),
    .Y(\u_rx_path/u_rx_framer/_100_ ));
 sky130_fd_sc_hd__nand2b_1 \u_rx_path/u_rx_framer/_770_  (.A_N(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [4]),
    .B(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [3]),
    .Y(\u_rx_path/u_rx_framer/_381_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_771_  (.A1(\u_rx_path/u_rx_framer/_231_ ),
    .A2(\u_rx_path/u_rx_framer/_381_ ),
    .B1(\u_rx_path/u_rx_framer/_234_ ),
    .Y(\u_rx_path/u_rx_framer/_382_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_772_  (.A1(\u_rx_path/u_rx_framer/_234_ ),
    .A2(\u_rx_path/u_rx_framer/_235_ ),
    .B1(\u_rx_path/u_rx_framer/_382_ ),
    .Y(\u_rx_path/u_rx_framer/_101_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_773_  (.A(\u_rx_path/u_rx_framer/_231_ ),
    .B(\u_rx_path/u_rx_framer/_234_ ),
    .Y(\u_rx_path/u_rx_framer/_383_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_774_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [1]),
    .A2(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [2]),
    .Y(\u_rx_path/u_rx_framer/_384_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_775_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [4]),
    .B(\u_rx_path/u_rx_framer/_236_ ),
    .Y(\u_rx_path/u_rx_framer/_385_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_776_  (.A1(\u_rx_path/u_rx_framer/_383_ ),
    .A2(\u_rx_path/u_rx_framer/_384_ ),
    .B1(\u_rx_path/u_rx_framer/_385_ ),
    .Y(\u_rx_path/u_rx_framer/_102_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_777_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [3]),
    .A2(\u_rx_path/u_rx_framer/_286_ ),
    .B1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [4]),
    .Y(\u_rx_path/u_rx_framer/_386_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_778_  (.A(\u_rx_path/u_rx_framer/_291_ ),
    .B(\u_rx_path/u_rx_framer/_386_ ),
    .Y(\u_rx_path/u_rx_framer/_103_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_779_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [1]),
    .A2(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_387_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_780_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [1]),
    .A2(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [0]),
    .B1(\u_rx_path/u_rx_framer/_387_ ),
    .Y(\u_rx_path/u_rx_framer/_388_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_781_  (.A(\u_rx_path/u_rx_framer/_385_ ),
    .B(\u_rx_path/u_rx_framer/_388_ ),
    .Y(\u_rx_path/u_rx_framer/_104_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_782_  (.A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [0]),
    .A2(\u_rx_path/u_rx_framer/_162_ ),
    .B1(\u_rx_path/u_rx_framer/_385_ ),
    .Y(\u_rx_path/u_rx_framer/_105_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_783_  (.A1(\u_rx_path/u_rx_framer/byte_shreg [3]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [2]),
    .X(\u_rx_path/u_rx_framer/_106_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_784_  (.A1(\u_rx_path/u_rx_framer/byte_shreg [2]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [1]),
    .X(\u_rx_path/u_rx_framer/_107_ ));
 sky130_fd_sc_hd__a31oi_1 \u_rx_path/u_rx_framer/_785_  (.A1(\u_rx_path/u_rx_framer/bit_count [1]),
    .A2(\u_rx_path/u_rx_framer/bit_count [0]),
    .A3(\u_rx_path/u_rx_framer/_197_ ),
    .B1(\u_rx_path/u_rx_framer/bit_count [2]),
    .Y(\u_rx_path/u_rx_framer/_389_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_786_  (.A1(\u_rx_path/u_rx_framer/_132_ ),
    .A2(\u_rx_path/u_rx_framer/_195_ ),
    .B1(\u_rx_path/u_rx_framer/_196_ ),
    .Y(\u_rx_path/u_rx_framer/_390_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_787_  (.A(\u_rx_path/u_rx_framer/_389_ ),
    .B(\u_rx_path/u_rx_framer/_390_ ),
    .Y(\u_rx_path/u_rx_framer/_108_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_788_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [3]),
    .B(\u_rx_path/u_rx_framer/_229_ ),
    .Y(\u_rx_path/u_rx_framer/_391_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_789_  (.A(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [3]),
    .B(\u_rx_path/net40 ),
    .C(\u_rx_path/u_rx_framer/_231_ ),
    .Y(\u_rx_path/u_rx_framer/_392_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_790_  (.A(\u_rx_path/u_rx_framer/_391_ ),
    .B(\u_rx_path/u_rx_framer/_392_ ),
    .Y(\u_rx_path/u_rx_framer/_109_ ));
 sky130_fd_sc_hd__mux2i_1 \u_rx_path/u_rx_framer/_791_  (.A0(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [2]),
    .A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [2]),
    .S(\u_rx_path/net40 ),
    .Y(\u_rx_path/u_rx_framer/_393_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_792_  (.A(\u_rx_path/u_rx_framer/_162_ ),
    .B(\u_rx_path/u_rx_framer/_393_ ),
    .Y(\u_rx_path/u_rx_framer/_110_ ));
 sky130_fd_sc_hd__mux2i_1 \u_rx_path/u_rx_framer/_793_  (.A0(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [1]),
    .A1(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [1]),
    .S(\u_rx_path/net40 ),
    .Y(\u_rx_path/u_rx_framer/_394_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_794_  (.A(\u_rx_path/u_rx_framer/_162_ ),
    .B(\u_rx_path/u_rx_framer/_394_ ),
    .Y(\u_rx_path/u_rx_framer/_111_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_795_  (.A1(\u_rx_path/out_bit ),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [7]),
    .X(\u_rx_path/u_rx_framer/_112_ ));
 sky130_fd_sc_hd__a22o_1 \u_rx_path/u_rx_framer/_796_  (.A1(\u_rx_path/u_rx_framer/byte_shreg [7]),
    .A2(\u_rx_path/u_rx_framer/net22 ),
    .B1(\u_rx_path/u_rx_framer/_284_ ),
    .B2(\u_rx_path/u_rx_framer/byte_shreg [6]),
    .X(\u_rx_path/u_rx_framer/_113_ ));
 sky130_fd_sc_hd__inv_1 \u_rx_path/u_rx_framer/_797_  (.A(\u_rx_path/u_rx_framer/se0_run [19]),
    .Y(\u_rx_path/u_rx_framer/_395_ ));
 sky130_fd_sc_hd__o21ai_0 \u_rx_path/u_rx_framer/_798_  (.A1(\u_rx_path/u_rx_framer/se0_run [18]),
    .A2(\u_rx_path/u_rx_framer/_157_ ),
    .B1(\u_rx_path/u_rx_framer/_231_ ),
    .Y(\u_rx_path/u_rx_framer/_396_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_799_  (.A1(\u_rx_path/u_rx_framer/_395_ ),
    .A2(\u_rx_path/u_rx_framer/_158_ ),
    .B1(\u_rx_path/u_rx_framer/_396_ ),
    .Y(\u_rx_path/u_rx_framer/_114_ ));
 sky130_fd_sc_hd__nand3_1 \u_rx_path/u_rx_framer/_800_  (.A(\u_rx_path/u_rx_framer/se0_run [15]),
    .B(\u_rx_path/u_rx_framer/se0_run [16]),
    .C(\u_rx_path/u_rx_framer/_156_ ),
    .Y(\u_rx_path/u_rx_framer/_397_ ));
 sky130_fd_sc_hd__xor2_1 \u_rx_path/u_rx_framer/_801_  (.A(\u_rx_path/u_rx_framer/se0_run [17]),
    .B(\u_rx_path/u_rx_framer/_397_ ),
    .X(\u_rx_path/u_rx_framer/_398_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_802_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_398_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_115_ ));
 sky130_fd_sc_hd__a21o_1 \u_rx_path/u_rx_framer/_803_  (.A1(\u_rx_path/u_rx_framer/se0_run [15]),
    .A2(\u_rx_path/u_rx_framer/_156_ ),
    .B1(\u_rx_path/u_rx_framer/se0_run [16]),
    .X(\u_rx_path/u_rx_framer/_399_ ));
 sky130_fd_sc_hd__nand2_1 \u_rx_path/u_rx_framer/_804_  (.A(\u_rx_path/u_rx_framer/_397_ ),
    .B(\u_rx_path/u_rx_framer/_399_ ),
    .Y(\u_rx_path/u_rx_framer/_400_ ));
 sky130_fd_sc_hd__a21oi_1 \u_rx_path/u_rx_framer/_805_  (.A1(\u_rx_path/u_rx_framer/_159_ ),
    .A2(\u_rx_path/u_rx_framer/_400_ ),
    .B1(\u_rx_path/u_rx_framer/_162_ ),
    .Y(\u_rx_path/u_rx_framer/_116_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_806_  (.A(\u_rx_path/u_rx_framer/sync_hold ),
    .B(\u_rx_path/u_rx_framer/_196_ ),
    .Y(\u_rx_path/u_rx_framer/_401_ ));
 sky130_fd_sc_hd__or4_1 \u_rx_path/u_rx_framer/_807_  (.A(\u_rx_path/u_rx_framer/j_run [10]),
    .B(\u_rx_path/u_rx_framer/j_run [12]),
    .C(\u_rx_path/u_rx_framer/j_run [15]),
    .D(\u_rx_path/u_rx_framer/j_run [16]),
    .X(\u_rx_path/u_rx_framer/_402_ ));
 sky130_fd_sc_hd__a2111oi_0 \u_rx_path/u_rx_framer/_808_  (.A1(\u_rx_path/u_rx_framer/j_run [7]),
    .A2(\u_rx_path/u_rx_framer/j_run [6]),
    .B1(\u_rx_path/u_rx_framer/j_run [8]),
    .C1(\u_rx_path/u_rx_framer/j_run [9]),
    .D1(\u_rx_path/u_rx_framer/_402_ ),
    .Y(\u_rx_path/u_rx_framer/_403_ ));
 sky130_fd_sc_hd__nor3_1 \u_rx_path/u_rx_framer/_809_  (.A(\u_rx_path/u_rx_framer/j_run [17]),
    .B(\u_rx_path/u_rx_framer/j_run [18]),
    .C(\u_rx_path/u_rx_framer/j_run [19]),
    .Y(\u_rx_path/u_rx_framer/_404_ ));
 sky130_fd_sc_hd__nand4_1 \u_rx_path/u_rx_framer/_810_  (.A(\u_rx_path/u_rx_framer/_136_ ),
    .B(\u_rx_path/u_rx_framer/_336_ ),
    .C(\u_rx_path/u_rx_framer/_403_ ),
    .D(\u_rx_path/u_rx_framer/_404_ ),
    .Y(\u_rx_path/u_rx_framer/_405_ ));
 sky130_fd_sc_hd__nor2_1 \u_rx_path/u_rx_framer/_811_  (.A(\u_rx_path/u_rx_framer/_401_ ),
    .B(\u_rx_path/u_rx_framer/_405_ ),
    .Y(\u_rx_path/u_rx_framer/_117_ ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_812_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_111_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_813_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_110_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_814_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_109_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_815_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_025_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_age [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_816_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_rx_framer/_026_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/rx_error_144 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_817_  (.CLK(clknet_leaf_29_clk_144),
    .D(\u_rx_path/u_rx_framer/_105_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_818_  (.CLK(clknet_leaf_29_clk_144),
    .D(\u_rx_path/u_rx_framer/_104_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_819_  (.CLK(clknet_leaf_29_clk_144),
    .D(\u_rx_path/u_rx_framer/_102_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_820_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_101_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_821_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_027_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_cycles [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_822_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_rx_framer/_100_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_823_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_rx_framer/_099_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_824_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_rx_framer/_098_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_825_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_097_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_826_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_096_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_827_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_095_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_828_  (.CLK(clknet_leaf_29_clk_144),
    .D(\u_rx_path/u_rx_framer/_093_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_829_  (.CLK(clknet_leaf_26_clk_144),
    .D(\u_rx_path/u_rx_framer/_092_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_830_  (.CLK(clknet_leaf_29_clk_144),
    .D(\u_rx_path/u_rx_framer/_091_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [8]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_831_  (.CLK(clknet_leaf_26_clk_144),
    .D(\u_rx_path/u_rx_framer/_090_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [9]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_832_  (.CLK(clknet_leaf_26_clk_144),
    .D(\u_rx_path/u_rx_framer/_089_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [10]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_833_  (.CLK(clknet_leaf_26_clk_144),
    .D(\u_rx_path/u_rx_framer/_088_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [11]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_834_  (.CLK(clknet_leaf_29_clk_144),
    .D(\u_rx_path/u_rx_framer/_087_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [12]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_835_  (.CLK(clknet_leaf_28_clk_144),
    .D(\u_rx_path/u_rx_framer/_086_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [13]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_836_  (.CLK(clknet_leaf_28_clk_144),
    .D(\u_rx_path/u_rx_framer/_085_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [14]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_837_  (.CLK(clknet_leaf_28_clk_144),
    .D(\u_rx_path/u_rx_framer/_084_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [15]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_838_  (.CLK(clknet_leaf_28_clk_144),
    .D(\u_rx_path/u_rx_framer/_083_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [16]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_839_  (.CLK(clknet_leaf_28_clk_144),
    .D(\u_rx_path/u_rx_framer/_082_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [17]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_840_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_081_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [18]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_841_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_080_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [19]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_842_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_079_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [20]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_843_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_076_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [21]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_844_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_074_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [22]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_845_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_073_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [23]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_846_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_rx_path/u_rx_framer/_071_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [24]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_847_  (.CLK(clknet_leaf_27_clk_144),
    .D(\u_rx_path/u_rx_framer/_070_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [25]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_848_  (.CLK(clknet_leaf_21_clk_144),
    .D(\u_rx_path/u_rx_framer/_069_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [26]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_849_  (.CLK(clknet_leaf_21_clk_144),
    .D(\u_rx_path/u_rx_framer/_068_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [27]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_850_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_rx_path/u_rx_framer/_067_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [28]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_851_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_rx_path/u_rx_framer/_066_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [29]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_852_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_rx_path/u_rx_framer/_065_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [30]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_853_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_rx_path/u_rx_framer/_028_ ),
    .RESET_B(\u_rx_path/net42 ),
    .Q(\u_rx_path/u_rx_framer/active_cycles [31]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_854_  (.CLK(clknet_leaf_2_clk_144),
    .D(\u_rx_path/u_rx_framer/_062_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/rx_byte_144 [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_855_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/u_rx_framer/_061_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/rx_byte_144 [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_856_  (.CLK(clknet_leaf_4_clk_144),
    .D(\u_rx_path/u_rx_framer/_060_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/rx_byte_144 [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_857_  (.CLK(clknet_leaf_5_clk_144),
    .D(\u_rx_path/u_rx_framer/_059_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/rx_byte_144 [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_858_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_framer/_058_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/rx_byte_144 [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_859_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_057_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/rx_byte_144 [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_860_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_framer/_056_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/rx_byte_144 [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_861_  (.CLK(clknet_leaf_39_clk_144),
    .D(\u_rx_path/u_rx_framer/_029_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/rx_byte_144 [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_862_  (.CLK(clknet_leaf_25_clk_144),
    .D(\u_rx_path/u_rx_framer/_072_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/rx_active_144 ));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_863_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_rx_framer/_054_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [0]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_864_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_053_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [1]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_865_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_052_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [2]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_866_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_051_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [3]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_867_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_rx_framer/_050_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [4]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_868_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_049_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [5]));
 sky130_fd_sc_hd__dfstp_2 \u_rx_path/u_rx_framer/_869_  (.CLK(clknet_leaf_30_clk_144),
    .D(\u_rx_path/u_rx_framer/_075_ ),
    .SET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_shreg [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_870_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_077_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_edge_seen ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_871_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_044_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_872_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_043_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_873_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_042_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_874_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_041_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_875_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_040_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_876_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_039_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_877_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_038_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_878_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_037_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_879_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_rx_framer/_036_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [8]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_880_  (.CLK(clknet_leaf_39_clk_144),
    .D(\u_rx_path/u_rx_framer/_035_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [9]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_881_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_034_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [10]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_882_  (.CLK(clknet_leaf_37_clk_144),
    .D(\u_rx_path/u_rx_framer/_033_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [11]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_883_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_032_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [12]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_884_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_031_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [13]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_885_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_030_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [14]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_886_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_rx_framer/_024_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [15]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_887_  (.CLK(clknet_leaf_39_clk_144),
    .D(\u_rx_path/u_rx_framer/_023_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [16]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_888_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_rx_framer/_022_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [17]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_889_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_rx_framer/_021_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [18]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_890_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_rx_framer/_078_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/j_run [19]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_891_  (.CLK(clknet_leaf_35_clk_144),
    .D(\u_rx_path/u_rx_framer/_018_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_892_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_017_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_893_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_016_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_894_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_015_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_895_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_014_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_896_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_013_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_897_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_012_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_898_  (.CLK(clknet_leaf_36_clk_144),
    .D(\u_rx_path/u_rx_framer/_011_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_899_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_010_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [8]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_900_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_009_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [9]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_901_  (.CLK(clknet_leaf_35_clk_144),
    .D(\u_rx_path/u_rx_framer/_008_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [10]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_902_  (.CLK(clknet_leaf_35_clk_144),
    .D(\u_rx_path/u_rx_framer/_007_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [11]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_903_  (.CLK(clknet_leaf_35_clk_144),
    .D(\u_rx_path/u_rx_framer/_006_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [12]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_904_  (.CLK(clknet_leaf_35_clk_144),
    .D(\u_rx_path/u_rx_framer/_005_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [13]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_905_  (.CLK(clknet_leaf_35_clk_144),
    .D(\u_rx_path/u_rx_framer/_004_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [14]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_906_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_003_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [15]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_907_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_116_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [16]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_908_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_115_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/se0_run [17]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_909_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_114_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [18]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_910_  (.CLK(clknet_leaf_34_clk_144),
    .D(\u_rx_path/u_rx_framer/_094_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/se0_run [19]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_911_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_063_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_912_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_055_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_913_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_048_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_914_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_047_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_915_  (.CLK(clknet_leaf_33_clk_144),
    .D(\u_rx_path/u_rx_framer/_103_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/g_eop_duration_qualify.se0_since [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_916_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_rx_framer/_020_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/bit_count [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_917_  (.CLK(clknet_leaf_31_clk_144),
    .D(\u_rx_path/u_rx_framer/_019_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/bit_count [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_918_  (.CLK(clknet_leaf_24_clk_144),
    .D(\u_rx_path/u_rx_framer/_108_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/bit_count [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_919_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_framer/_107_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_920_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_framer/_106_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_921_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_framer/_064_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_922_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_046_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_923_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_045_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_924_  (.CLK(clknet_leaf_38_clk_144),
    .D(\u_rx_path/u_rx_framer/_113_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_925_  (.CLK(clknet_leaf_39_clk_144),
    .D(\u_rx_path/u_rx_framer/_112_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/u_rx_framer/byte_shreg [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_926_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_117_ ),
    .RESET_B(\u_rx_path/net43 ),
    .Q(\u_rx_path/u_rx_framer/sync_hold ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_927_  (.CLK(clknet_leaf_3_clk_144),
    .D(\u_rx_path/u_rx_framer/_001_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/rx_byte_valid_144 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_928_  (.CLK(clknet_leaf_32_clk_144),
    .D(\u_rx_path/u_rx_framer/_000_ ),
    .RESET_B(\u_rx_path/rst_144_n ),
    .Q(\u_rx_path/bus_reset_144 ));
 sky130_fd_sc_hd__dfrtp_1 \u_rx_path/u_rx_framer/_929_  (.CLK(clknet_leaf_0_clk_144),
    .D(\u_rx_path/u_rx_framer/_002_ ),
    .RESET_B(\u_rx_path/net44 ),
    .Q(\u_rx_path/suspend_144 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_framer/place22  (.A(\u_rx_path/u_rx_framer/_200_ ),
    .X(\u_rx_path/u_rx_framer/net22 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_framer/place30  (.A(\u_rx_path/u_rx_framer/_253_ ),
    .X(\u_rx_path/u_rx_framer/net30 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_framer/place31  (.A(\u_rx_path/u_rx_framer/_208_ ),
    .X(\u_rx_path/u_rx_framer/net31 ));
 sky130_fd_sc_hd__buf_4 \u_rx_path/u_rx_framer/place38  (.A(\u_rx_path/u_rx_framer/_213_ ),
    .X(\u_rx_path/u_rx_framer/net38 ));
 sky130_fd_sc_hd__nand3_1 \u_tx_serializer/_05_  (.A(\u_tx_serializer/div_cnt [0]),
    .B(\u_tx_serializer/div_cnt [1]),
    .C(\u_tx_serializer/div_cnt [3]),
    .Y(\u_tx_serializer/_01_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/_06_  (.A(\u_tx_serializer/div_cnt [2]),
    .B(\u_tx_serializer/_01_ ),
    .Y(\u_tx_serializer/bit_stb ));
 sky130_fd_sc_hd__a21oi_1 \u_tx_serializer/_07_  (.A1(\u_tx_serializer/div_cnt [0]),
    .A2(\u_tx_serializer/div_cnt [1]),
    .B1(\u_tx_serializer/div_cnt [2]),
    .Y(\u_tx_serializer/_02_ ));
 sky130_fd_sc_hd__o211a_1 \u_tx_serializer/_08_  (.A1(\u_tx_serializer/div_cnt [2]),
    .A2(\u_tx_serializer/div_cnt [3]),
    .B1(\u_tx_serializer/div_cnt [0]),
    .C1(\u_tx_serializer/div_cnt [1]),
    .X(\u_tx_serializer/_03_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/_09_  (.A(\u_tx_serializer/_02_ ),
    .B(\u_tx_serializer/_03_ ),
    .Y(\u_tx_serializer/_00_ [2]));
 sky130_fd_sc_hd__xor2_1 \u_tx_serializer/_10_  (.A(\u_tx_serializer/div_cnt [0]),
    .B(\u_tx_serializer/div_cnt [1]),
    .X(\u_tx_serializer/_00_ [1]));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/_11_  (.A1(\u_tx_serializer/div_cnt [0]),
    .A2(\u_tx_serializer/div_cnt [1]),
    .A3(\u_tx_serializer/div_cnt [2]),
    .B1(\u_tx_serializer/div_cnt [3]),
    .Y(\u_tx_serializer/_04_ ));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/_12_  (.A1(\u_tx_serializer/div_cnt [0]),
    .A2(\u_tx_serializer/div_cnt [1]),
    .A3(\u_tx_serializer/div_cnt [3]),
    .B1(\u_tx_serializer/_04_ ),
    .Y(\u_tx_serializer/_00_ [3]));
 sky130_fd_sc_hd__inv_1 \u_tx_serializer/_13_  (.A(\u_tx_serializer/div_cnt [0]),
    .Y(\u_tx_serializer/_00_ [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/_14_  (.CLK(clknet_leaf_23_clk_144),
    .D(\u_tx_serializer/_00_ [0]),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/div_cnt [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/_15_  (.CLK(clknet_leaf_22_clk_144),
    .D(\u_tx_serializer/_00_ [1]),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/div_cnt [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/_16_  (.CLK(clknet_leaf_23_clk_144),
    .D(\u_tx_serializer/_00_ [2]),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/div_cnt [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/_17_  (.CLK(clknet_leaf_21_clk_144),
    .D(\u_tx_serializer/_00_ [3]),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/div_cnt [3]));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_063_  (.A0(\u_tx_serializer/u_framer/state [3]),
    .A1(\u_tx_serializer/u_framer/state [5]),
    .S(\u_tx_serializer/u_framer/net33 ),
    .X(\u_tx_serializer/u_framer/_003_ ));
 sky130_fd_sc_hd__inv_1 \u_tx_serializer/u_framer/_064_  (.A(\u_tx_serializer/u_framer/net33 ),
    .Y(\u_tx_serializer/u_framer/_039_ ));
 sky130_fd_sc_hd__nand4_1 \u_tx_serializer/u_framer/_067_  (.A(\u_tx_serializer/u_framer/bit_idx [0]),
    .B(\u_tx_serializer/u_framer/bit_idx [1]),
    .C(\u_tx_serializer/u_framer/net33 ),
    .D(\u_tx_serializer/u_framer/bit_idx [2]),
    .Y(\u_tx_serializer/u_framer/_042_ ));
 sky130_fd_sc_hd__o211ai_1 \u_tx_serializer/u_framer/_069_  (.A1(\u_tx_serializer/u_framer/_039_ ),
    .A2(\u_tx_serializer/stuff_consume ),
    .B1(\u_tx_serializer/u_framer/_042_ ),
    .C1(\u_tx_serializer/u_framer/state [2]),
    .Y(\u_tx_serializer/u_framer/_044_ ));
 sky130_fd_sc_hd__and3_1 \u_tx_serializer/u_framer/_070_  (.A(\u_tx_serializer/u_framer/bit_idx [0]),
    .B(\u_tx_serializer/u_framer/bit_idx [1]),
    .C(\u_tx_serializer/u_framer/bit_idx [2]),
    .X(\u_tx_serializer/u_framer/_045_ ));
 sky130_fd_sc_hd__and2_1 \u_tx_serializer/u_framer/_071_  (.A(\u_tx_serializer/u_framer/net33 ),
    .B(txvalid_s3),
    .X(\u_tx_serializer/u_framer/_046_ ));
 sky130_fd_sc_hd__and2_1 \u_tx_serializer/u_framer/_072_  (.A(\u_tx_serializer/u_framer/state [2]),
    .B(\u_tx_serializer/stuff_consume ),
    .X(\u_tx_serializer/u_framer/_047_ ));
 sky130_fd_sc_hd__nand3_1 \u_tx_serializer/u_framer/_073_  (.A(\u_tx_serializer/u_framer/_045_ ),
    .B(\u_tx_serializer/u_framer/_046_ ),
    .C(\u_tx_serializer/u_framer/_047_ ),
    .Y(\u_tx_serializer/u_framer/_048_ ));
 sky130_fd_sc_hd__nor2b_1 \u_tx_serializer/u_framer/_074_  (.A(\u_tx_serializer/stuff_consume ),
    .B_N(\u_tx_serializer/u_framer/state [2]),
    .Y(\u_tx_serializer/u_framer/_049_ ));
 sky130_fd_sc_hd__and4_1 \u_tx_serializer/u_framer/_075_  (.A(\u_tx_serializer/u_framer/bit_idx [0]),
    .B(\u_tx_serializer/u_framer/bit_idx [1]),
    .C(\u_tx_serializer/u_framer/state [4]),
    .D(\u_tx_serializer/u_framer/bit_idx [2]),
    .X(\u_tx_serializer/u_framer/_050_ ));
 sky130_fd_sc_hd__o21ai_0 \u_tx_serializer/u_framer/_076_  (.A1(\u_tx_serializer/u_framer/_049_ ),
    .A2(\u_tx_serializer/u_framer/_050_ ),
    .B1(\u_tx_serializer/u_framer/net33 ),
    .Y(\u_tx_serializer/u_framer/_051_ ));
 sky130_fd_sc_hd__nand3_1 \u_tx_serializer/u_framer/_077_  (.A(\u_tx_serializer/u_framer/_044_ ),
    .B(\u_tx_serializer/u_framer/_048_ ),
    .C(\u_tx_serializer/u_framer/_051_ ),
    .Y(\u_tx_serializer/u_framer/_002_ ));
 sky130_fd_sc_hd__inv_1 \u_tx_serializer/u_framer/_078_  (.A(\u_tx_serializer/u_framer/state [6]),
    .Y(\u_tx_serializer/u_framer/_052_ ));
 sky130_fd_sc_hd__nand4bb_1 \u_tx_serializer/u_framer/_079_  (.A_N(txvalid_s3),
    .B_N(\u_tx_serializer/stuff_pending_after ),
    .C(\u_tx_serializer/u_framer/_045_ ),
    .D(\u_tx_serializer/u_framer/_047_ ),
    .Y(\u_tx_serializer/u_framer/_053_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_080_  (.A(\u_tx_serializer/u_framer/net33 ),
    .B(\u_tx_serializer/u_framer/state [1]),
    .Y(\u_tx_serializer/u_framer/_054_ ));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/u_framer/_081_  (.A1(\u_tx_serializer/u_framer/_052_ ),
    .A2(\u_tx_serializer/u_framer/net33 ),
    .A3(\u_tx_serializer/u_framer/_053_ ),
    .B1(\u_tx_serializer/u_framer/_054_ ),
    .Y(\u_tx_serializer/u_framer/_001_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_082_  (.A0(\u_tx_serializer/u_framer/state [5]),
    .A1(\u_tx_serializer/u_framer/state [1]),
    .S(\u_tx_serializer/u_framer/net33 ),
    .X(\u_tx_serializer/u_framer/_005_ ));
 sky130_fd_sc_hd__inv_1 \u_tx_serializer/u_framer/_083_  (.A(\u_tx_serializer/u_framer/state [0]),
    .Y(\u_tx_serializer/u_framer/_055_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_084_  (.A(\u_tx_serializer/u_framer/net33 ),
    .B(\u_tx_serializer/u_framer/state [7]),
    .Y(\u_tx_serializer/u_framer/_056_ ));
 sky130_fd_sc_hd__o21ai_0 \u_tx_serializer/u_framer/_085_  (.A1(\u_tx_serializer/u_framer/_055_ ),
    .A2(\u_tx_serializer/u_framer/_046_ ),
    .B1(\u_tx_serializer/u_framer/_056_ ),
    .Y(\u_tx_serializer/u_framer/_000_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_086_  (.A(\u_tx_serializer/u_framer/_045_ ),
    .B(\u_tx_serializer/u_framer/_047_ ),
    .Y(\u_tx_serializer/u_framer/_057_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_087_  (.A(\u_tx_serializer/u_framer/net33 ),
    .B(\u_tx_serializer/stuff_pending_after ),
    .Y(\u_tx_serializer/u_framer/_058_ ));
 sky130_fd_sc_hd__o32ai_1 \u_tx_serializer/u_framer/_088_  (.A1(txvalid_s3),
    .A2(\u_tx_serializer/u_framer/_057_ ),
    .A3(\u_tx_serializer/u_framer/_058_ ),
    .B1(\u_tx_serializer/u_framer/net33 ),
    .B2(\u_tx_serializer/u_framer/_052_ ),
    .Y(\u_tx_serializer/u_framer/_006_ ));
 sky130_fd_sc_hd__nor4_1 \u_tx_serializer/u_framer/_089_  (.A(\u_tx_serializer/u_framer/state [6]),
    .B(\u_tx_serializer/u_framer/state [2]),
    .C(\u_tx_serializer/u_framer/state [4]),
    .D(\u_tx_serializer/u_framer/state [1]),
    .Y(\u_tx_serializer/u_framer/_059_ ));
 sky130_fd_sc_hd__nor3_1 \u_tx_serializer/u_framer/_090_  (.A(\u_tx_serializer/u_framer/state [3]),
    .B(\u_tx_serializer/u_framer/state [5]),
    .C(\u_tx_serializer/u_framer/state [7]),
    .Y(\u_tx_serializer/u_framer/_060_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_091_  (.A(\u_tx_serializer/u_framer/_059_ ),
    .B(\u_tx_serializer/u_framer/_060_ ),
    .Y(ser_tx_drive_en));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_092_  (.A(txvalid_s3),
    .B(\u_tx_serializer/u_framer/state [0]),
    .Y(\u_tx_serializer/u_framer/_061_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_093_  (.A(\u_tx_serializer/u_framer/_039_ ),
    .B(\u_tx_serializer/u_framer/_061_ ),
    .Y(\u_tx_serializer/nrzi_sof ));
 sky130_fd_sc_hd__a21o_1 \u_tx_serializer/u_framer/_094_  (.A1(\u_tx_serializer/u_framer/state [4]),
    .A2(\u_tx_serializer/u_framer/_042_ ),
    .B1(\u_tx_serializer/nrzi_sof ),
    .X(\u_tx_serializer/u_framer/_004_ ));
 sky130_fd_sc_hd__nor3_1 \u_tx_serializer/u_framer/_095_  (.A(\u_tx_serializer/u_framer/state [7]),
    .B(\u_tx_serializer/nrzi_level ),
    .C(\u_tx_serializer/u_framer/_059_ ),
    .Y(\u_tx_serializer/u_framer/_020_ ));
 sky130_fd_sc_hd__nor3_1 \u_tx_serializer/u_framer/_096_  (.A(\u_tx_serializer/u_framer/state [3]),
    .B(\u_tx_serializer/u_framer/state [5]),
    .C(\u_tx_serializer/u_framer/_020_ ),
    .Y(ser_tx_dp));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_097_  (.A0(\u_tx_serializer/u_framer/state [7]),
    .A1(\u_tx_serializer/u_framer/state [3]),
    .S(\u_tx_serializer/u_framer/net33 ),
    .X(\u_tx_serializer/u_framer/_007_ ));
 sky130_fd_sc_hd__nor3b_1 \u_tx_serializer/u_framer/_098_  (.A(\u_tx_serializer/u_framer/state [3]),
    .B(\u_tx_serializer/u_framer/state [5]),
    .C_N(\u_tx_serializer/u_framer/_020_ ),
    .Y(ser_tx_dn));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_099_  (.A(\u_tx_serializer/u_framer/_055_ ),
    .B(\u_tx_serializer/u_framer/_057_ ),
    .Y(ser_txready));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_100_  (.A(\u_tx_serializer/u_framer/state [2]),
    .B(\u_tx_serializer/u_framer/state [4]),
    .Y(\u_tx_serializer/u_framer/_021_ ));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/u_framer/_101_  (.A1(\u_tx_serializer/u_framer/_052_ ),
    .A2(\u_tx_serializer/u_framer/_021_ ),
    .A3(\u_tx_serializer/u_framer/_061_ ),
    .B1(\u_tx_serializer/u_framer/_039_ ),
    .Y(\u_tx_serializer/nrzi_bit_stb ));
 sky130_fd_sc_hd__nor2b_1 \u_tx_serializer/u_framer/_102_  (.A(opmode_s2[0]),
    .B_N(opmode_s2[1]),
    .Y(\u_tx_serializer/stuff_bypass ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_103_  (.A(\u_tx_serializer/u_framer/state [6]),
    .B(\u_tx_serializer/u_framer/state [2]),
    .Y(\u_tx_serializer/u_framer/_022_ ));
 sky130_fd_sc_hd__nor2b_1 \u_tx_serializer/u_framer/_104_  (.A(\u_tx_serializer/u_framer/_022_ ),
    .B_N(\u_tx_serializer/stuff_bypass ),
    .Y(\u_tx_serializer/nrzi_bypass ));
 sky130_fd_sc_hd__nor2b_1 \u_tx_serializer/u_framer/_105_  (.A(\u_tx_serializer/u_framer/state [4]),
    .B_N(\u_tx_serializer/stuff_bit_out ),
    .Y(\u_tx_serializer/u_framer/_023_ ));
 sky130_fd_sc_hd__o21a_1 \u_tx_serializer/u_framer/_106_  (.A1(\u_tx_serializer/u_framer/_050_ ),
    .A2(\u_tx_serializer/u_framer/_023_ ),
    .B1(\u_tx_serializer/u_framer/_061_ ),
    .X(\u_tx_serializer/nrzi_bit_in ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_107_  (.A(\u_tx_serializer/u_framer/_039_ ),
    .B(\u_tx_serializer/u_framer/_022_ ),
    .Y(\u_tx_serializer/stuff_bit_stb ));
 sky130_fd_sc_hd__nand4b_1 \u_tx_serializer/u_framer/_108_  (.A_N(\u_tx_serializer/u_framer/bit_idx [2]),
    .B(\u_tx_serializer/u_framer/first_byte ),
    .C(\u_tx_serializer/u_framer/state [2]),
    .D(\u_tx_serializer/u_framer/net33 ),
    .Y(\u_tx_serializer/u_framer/_024_ ));
 sky130_fd_sc_hd__nor3_1 \u_tx_serializer/u_framer/_109_  (.A(\u_tx_serializer/u_framer/bit_idx [0]),
    .B(\u_tx_serializer/u_framer/bit_idx [1]),
    .C(\u_tx_serializer/u_framer/_024_ ),
    .Y(\u_tx_serializer/stuff_sof ));
 sky130_fd_sc_hd__mux4_2 \u_tx_serializer/u_framer/_110_  (.A0(\u_tx_serializer/u_framer/byte_reg [0]),
    .A1(\u_tx_serializer/u_framer/byte_reg [4]),
    .A2(\u_tx_serializer/u_framer/byte_reg [2]),
    .A3(\u_tx_serializer/u_framer/byte_reg [6]),
    .S0(\u_tx_serializer/u_framer/bit_idx [2]),
    .S1(\u_tx_serializer/u_framer/bit_idx [1]),
    .X(\u_tx_serializer/u_framer/_025_ ));
 sky130_fd_sc_hd__mux4_2 \u_tx_serializer/u_framer/_111_  (.A0(\u_tx_serializer/u_framer/byte_reg [1]),
    .A1(\u_tx_serializer/u_framer/byte_reg [5]),
    .A2(\u_tx_serializer/u_framer/byte_reg [3]),
    .A3(\u_tx_serializer/u_framer/byte_reg [7]),
    .S0(\u_tx_serializer/u_framer/bit_idx [2]),
    .S1(\u_tx_serializer/u_framer/bit_idx [1]),
    .X(\u_tx_serializer/u_framer/_026_ ));
 sky130_fd_sc_hd__mux2i_1 \u_tx_serializer/u_framer/_112_  (.A0(\u_tx_serializer/u_framer/_025_ ),
    .A1(\u_tx_serializer/u_framer/_026_ ),
    .S(\u_tx_serializer/u_framer/bit_idx [0]),
    .Y(\u_tx_serializer/u_framer/_027_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_113_  (.A(\u_tx_serializer/u_framer/state [6]),
    .B(\u_tx_serializer/u_framer/_027_ ),
    .Y(\u_tx_serializer/stuff_bit_in ));
 sky130_fd_sc_hd__and4b_1 \u_tx_serializer/u_framer/_114_  (.A_N(\u_tx_serializer/u_framer/state [2]),
    .B(\u_tx_serializer/u_framer/net33 ),
    .C(txvalid_s3),
    .D(\u_tx_serializer/u_framer/state [0]),
    .X(\u_tx_serializer/u_framer/_028_ ));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/u_framer/_115_  (.A1(\u_tx_serializer/u_framer/_045_ ),
    .A2(\u_tx_serializer/u_framer/_046_ ),
    .A3(\u_tx_serializer/u_framer/_047_ ),
    .B1(\u_tx_serializer/u_framer/_028_ ),
    .Y(\u_tx_serializer/u_framer/_029_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_116_  (.A0(dataout_s2[6]),
    .A1(\u_tx_serializer/u_framer/byte_reg [6]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_008_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_117_  (.A0(dataout_s2[5]),
    .A1(\u_tx_serializer/u_framer/byte_reg [5]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_009_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_118_  (.A0(dataout_s2[4]),
    .A1(\u_tx_serializer/u_framer/byte_reg [4]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_010_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_119_  (.A0(dataout_s2[3]),
    .A1(\u_tx_serializer/u_framer/byte_reg [3]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_011_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_120_  (.A0(dataout_s2[2]),
    .A1(\u_tx_serializer/u_framer/byte_reg [2]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_012_ ));
 sky130_fd_sc_hd__a21o_1 \u_tx_serializer/u_framer/_121_  (.A1(\u_tx_serializer/u_framer/first_byte ),
    .A2(\u_tx_serializer/u_framer/_048_ ),
    .B1(\u_tx_serializer/u_framer/_028_ ),
    .X(\u_tx_serializer/u_framer/_013_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_122_  (.A0(dataout_s2[1]),
    .A1(\u_tx_serializer/u_framer/byte_reg [1]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_014_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_123_  (.A0(dataout_s2[0]),
    .A1(\u_tx_serializer/u_framer/byte_reg [0]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_015_ ));
 sky130_fd_sc_hd__o21ai_0 \u_tx_serializer/u_framer/_124_  (.A1(\u_tx_serializer/u_framer/state [2]),
    .A2(\u_tx_serializer/u_framer/state [4]),
    .B1(\u_tx_serializer/u_framer/bit_idx [0]),
    .Y(\u_tx_serializer/u_framer/_030_ ));
 sky130_fd_sc_hd__o21bai_1 \u_tx_serializer/u_framer/_125_  (.A1(\u_tx_serializer/u_framer/state [2]),
    .A2(\u_tx_serializer/u_framer/state [4]),
    .B1_N(\u_tx_serializer/u_framer/state [0]),
    .Y(\u_tx_serializer/u_framer/_031_ ));
 sky130_fd_sc_hd__a211o_1 \u_tx_serializer/u_framer/_126_  (.A1(\u_tx_serializer/u_framer/_061_ ),
    .A2(\u_tx_serializer/u_framer/_031_ ),
    .B1(\u_tx_serializer/u_framer/_039_ ),
    .C1(\u_tx_serializer/u_framer/_049_ ),
    .X(\u_tx_serializer/u_framer/_032_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_127_  (.A0(\u_tx_serializer/u_framer/_030_ ),
    .A1(\u_tx_serializer/u_framer/bit_idx [0]),
    .S(\u_tx_serializer/u_framer/_032_ ),
    .X(\u_tx_serializer/u_framer/_016_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_128_  (.A0(dataout_s2[7]),
    .A1(\u_tx_serializer/u_framer/byte_reg [7]),
    .S(\u_tx_serializer/u_framer/net21 ),
    .X(\u_tx_serializer/u_framer/_017_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_framer/_129_  (.A(\u_tx_serializer/u_framer/bit_idx [0]),
    .B(\u_tx_serializer/u_framer/bit_idx [1]),
    .Y(\u_tx_serializer/u_framer/_033_ ));
 sky130_fd_sc_hd__a2111oi_0 \u_tx_serializer/u_framer/_130_  (.A1(\u_tx_serializer/u_framer/_061_ ),
    .A2(\u_tx_serializer/u_framer/_031_ ),
    .B1(\u_tx_serializer/u_framer/_039_ ),
    .C1(\u_tx_serializer/u_framer/_033_ ),
    .D1(\u_tx_serializer/u_framer/_049_ ),
    .Y(\u_tx_serializer/u_framer/_034_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_framer/_131_  (.A(\u_tx_serializer/u_framer/_045_ ),
    .B(\u_tx_serializer/u_framer/_021_ ),
    .Y(\u_tx_serializer/u_framer/_035_ ));
 sky130_fd_sc_hd__o22a_1 \u_tx_serializer/u_framer/_132_  (.A1(\u_tx_serializer/u_framer/bit_idx [2]),
    .A2(\u_tx_serializer/u_framer/_034_ ),
    .B1(\u_tx_serializer/u_framer/_035_ ),
    .B2(\u_tx_serializer/u_framer/_032_ ),
    .X(\u_tx_serializer/u_framer/_018_ ));
 sky130_fd_sc_hd__o22ai_1 \u_tx_serializer/u_framer/_133_  (.A1(\u_tx_serializer/u_framer/bit_idx [0]),
    .A2(\u_tx_serializer/u_framer/bit_idx [1]),
    .B1(\u_tx_serializer/u_framer/state [2]),
    .B2(\u_tx_serializer/u_framer/state [4]),
    .Y(\u_tx_serializer/u_framer/_036_ ));
 sky130_fd_sc_hd__a21oi_1 \u_tx_serializer/u_framer/_134_  (.A1(\u_tx_serializer/u_framer/bit_idx [0]),
    .A2(\u_tx_serializer/u_framer/bit_idx [1]),
    .B1(\u_tx_serializer/u_framer/_036_ ),
    .Y(\u_tx_serializer/u_framer/_037_ ));
 sky130_fd_sc_hd__mux2_2 \u_tx_serializer/u_framer/_135_  (.A0(\u_tx_serializer/u_framer/_037_ ),
    .A1(\u_tx_serializer/u_framer/bit_idx [1]),
    .S(\u_tx_serializer/u_framer/_032_ ),
    .X(\u_tx_serializer/u_framer/_019_ ));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_136_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_framer/_015_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_137_  (.CLK(clknet_leaf_19_clk_144),
    .D(\u_tx_serializer/u_framer/_014_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_138_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_framer/_012_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_139_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_framer/_011_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_140_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_framer/_010_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_141_  (.CLK(clknet_leaf_19_clk_144),
    .D(\u_tx_serializer/u_framer/_009_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_142_  (.CLK(clknet_leaf_17_clk_144),
    .D(\u_tx_serializer/u_framer/_008_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_143_  (.CLK(clknet_leaf_17_clk_144),
    .D(\u_tx_serializer/u_framer/_017_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/byte_reg [7]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_144_  (.CLK(clknet_leaf_21_clk_144),
    .D(\u_tx_serializer/u_framer/_016_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_framer/bit_idx [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_145_  (.CLK(clknet_leaf_20_clk_144),
    .D(\u_tx_serializer/u_framer/_019_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_framer/bit_idx [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_146_  (.CLK(clknet_leaf_20_clk_144),
    .D(\u_tx_serializer/u_framer/_018_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/bit_idx [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_147_  (.CLK(clknet_leaf_21_clk_144),
    .D(\u_tx_serializer/u_framer/_013_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_framer/first_byte ));
 sky130_fd_sc_hd__dfstp_2 \u_tx_serializer/u_framer/_148_  (.CLK(clknet_leaf_14_clk_144),
    .D(\u_tx_serializer/u_framer/_000_ ),
    .SET_B(net45),
    .Q(\u_tx_serializer/u_framer/state [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_149_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_framer/_001_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/state [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_150_  (.CLK(clknet_leaf_21_clk_144),
    .D(\u_tx_serializer/u_framer/_002_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_framer/state [2]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_151_  (.CLK(clknet_leaf_14_clk_144),
    .D(\u_tx_serializer/u_framer/_003_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/state [3]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_152_  (.CLK(clknet_leaf_20_clk_144),
    .D(\u_tx_serializer/u_framer/_004_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_framer/state [4]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_153_  (.CLK(clknet_leaf_14_clk_144),
    .D(\u_tx_serializer/u_framer/_005_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/state [5]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_154_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_framer/_006_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/state [6]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_framer/_155_  (.CLK(clknet_leaf_14_clk_144),
    .D(\u_tx_serializer/u_framer/_007_ ),
    .RESET_B(net45),
    .Q(\u_tx_serializer/u_framer/state [7]));
 sky130_fd_sc_hd__buf_4 \u_tx_serializer/u_framer/place21  (.A(\u_tx_serializer/u_framer/_029_ ),
    .X(\u_tx_serializer/u_framer/net21 ));
 sky130_fd_sc_hd__buf_4 \u_tx_serializer/u_framer/place33  (.A(\u_tx_serializer/bit_stb ),
    .X(\u_tx_serializer/u_framer/net33 ));
 sky130_fd_sc_hd__o31ai_1 \u_tx_serializer/u_nrzi/_4_  (.A1(\u_tx_serializer/nrzi_bypass ),
    .A2(\u_tx_serializer/nrzi_level ),
    .A3(\u_tx_serializer/nrzi_sof ),
    .B1(\u_tx_serializer/nrzi_bit_in ),
    .Y(\u_tx_serializer/u_nrzi/_1_ ));
 sky130_fd_sc_hd__or4_1 \u_tx_serializer/u_nrzi/_5_  (.A(\u_tx_serializer/nrzi_bypass ),
    .B(\u_tx_serializer/nrzi_level ),
    .C(\u_tx_serializer/nrzi_sof ),
    .D(\u_tx_serializer/nrzi_bit_in ),
    .X(\u_tx_serializer/u_nrzi/_2_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_nrzi/_6_  (.A(\u_tx_serializer/nrzi_level ),
    .B(\u_tx_serializer/nrzi_bit_stb ),
    .Y(\u_tx_serializer/u_nrzi/_3_ ));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/u_nrzi/_7_  (.A1(\u_tx_serializer/nrzi_bit_stb ),
    .A2(\u_tx_serializer/u_nrzi/_1_ ),
    .A3(\u_tx_serializer/u_nrzi/_2_ ),
    .B1(\u_tx_serializer/u_nrzi/_3_ ),
    .Y(\u_tx_serializer/u_nrzi/_0_ ));
 sky130_fd_sc_hd__dfstp_2 \u_tx_serializer/u_nrzi/_8_  (.CLK(clknet_leaf_18_clk_144),
    .D(\u_tx_serializer/u_nrzi/_0_ ),
    .SET_B(net45),
    .Q(\u_tx_serializer/nrzi_level ));
 sky130_fd_sc_hd__nor2b_1 \u_tx_serializer/u_stuffer/_16_  (.A(\u_tx_serializer/u_stuffer/run [0]),
    .B_N(\u_tx_serializer/u_stuffer/run [1]),
    .Y(\u_tx_serializer/u_stuffer/_03_ ));
 sky130_fd_sc_hd__nor3b_1 \u_tx_serializer/u_stuffer/_17_  (.A(\u_tx_serializer/stuff_bypass ),
    .B(\u_tx_serializer/stuff_sof ),
    .C_N(\u_tx_serializer/u_stuffer/run [2]),
    .Y(\u_tx_serializer/u_stuffer/_04_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_stuffer/_18_  (.A(\u_tx_serializer/u_stuffer/_03_ ),
    .B(\u_tx_serializer/u_stuffer/_04_ ),
    .Y(\u_tx_serializer/stuff_consume ));
 sky130_fd_sc_hd__and2_1 \u_tx_serializer/u_stuffer/_19_  (.A(\u_tx_serializer/stuff_bit_in ),
    .B(\u_tx_serializer/stuff_consume ),
    .X(\u_tx_serializer/stuff_bit_out ));
 sky130_fd_sc_hd__nor2b_1 \u_tx_serializer/u_stuffer/_20_  (.A(\u_tx_serializer/u_stuffer/run [1]),
    .B_N(\u_tx_serializer/u_stuffer/run [0]),
    .Y(\u_tx_serializer/u_stuffer/_05_ ));
 sky130_fd_sc_hd__and3_1 \u_tx_serializer/u_stuffer/_21_  (.A(\u_tx_serializer/stuff_bit_in ),
    .B(\u_tx_serializer/u_stuffer/_04_ ),
    .C(\u_tx_serializer/u_stuffer/_05_ ),
    .X(\u_tx_serializer/stuff_pending_after ));
 sky130_fd_sc_hd__inv_1 \u_tx_serializer/u_stuffer/_22_  (.A(\u_tx_serializer/u_stuffer/run [2]),
    .Y(\u_tx_serializer/u_stuffer/_06_ ));
 sky130_fd_sc_hd__nand2b_1 \u_tx_serializer/u_stuffer/_23_  (.A_N(\u_tx_serializer/u_stuffer/run [0]),
    .B(\u_tx_serializer/u_stuffer/run [1]),
    .Y(\u_tx_serializer/u_stuffer/_07_ ));
 sky130_fd_sc_hd__nor2_1 \u_tx_serializer/u_stuffer/_24_  (.A(\u_tx_serializer/stuff_bypass ),
    .B(\u_tx_serializer/stuff_sof ),
    .Y(\u_tx_serializer/u_stuffer/_08_ ));
 sky130_fd_sc_hd__o2111ai_1 \u_tx_serializer/u_stuffer/_25_  (.A1(\u_tx_serializer/u_stuffer/_06_ ),
    .A2(\u_tx_serializer/u_stuffer/_07_ ),
    .B1(\u_tx_serializer/u_stuffer/_08_ ),
    .C1(\u_tx_serializer/stuff_bit_in ),
    .D1(\u_tx_serializer/stuff_bit_stb ),
    .Y(\u_tx_serializer/u_stuffer/_09_ ));
 sky130_fd_sc_hd__mux2i_1 \u_tx_serializer/u_stuffer/_26_  (.A0(\u_tx_serializer/u_stuffer/_09_ ),
    .A1(\u_tx_serializer/stuff_bit_stb ),
    .S(\u_tx_serializer/u_stuffer/run [0]),
    .Y(\u_tx_serializer/u_stuffer/_00_ ));
 sky130_fd_sc_hd__or3b_2 \u_tx_serializer/u_stuffer/_27_  (.A(\u_tx_serializer/stuff_bypass ),
    .B(\u_tx_serializer/stuff_sof ),
    .C_N(\u_tx_serializer/u_stuffer/run [2]),
    .X(\u_tx_serializer/u_stuffer/_10_ ));
 sky130_fd_sc_hd__a211oi_1 \u_tx_serializer/u_stuffer/_28_  (.A1(\u_tx_serializer/u_stuffer/_03_ ),
    .A2(\u_tx_serializer/u_stuffer/_10_ ),
    .B1(\u_tx_serializer/u_stuffer/_05_ ),
    .C1(\u_tx_serializer/stuff_sof ),
    .Y(\u_tx_serializer/u_stuffer/_11_ ));
 sky130_fd_sc_hd__nand2_1 \u_tx_serializer/u_stuffer/_29_  (.A(\u_tx_serializer/stuff_bit_in ),
    .B(\u_tx_serializer/stuff_bit_stb ),
    .Y(\u_tx_serializer/u_stuffer/_12_ ));
 sky130_fd_sc_hd__inv_1 \u_tx_serializer/u_stuffer/_30_  (.A(\u_tx_serializer/u_stuffer/run [1]),
    .Y(\u_tx_serializer/u_stuffer/_13_ ));
 sky130_fd_sc_hd__o32ai_1 \u_tx_serializer/u_stuffer/_31_  (.A1(\u_tx_serializer/stuff_bypass ),
    .A2(\u_tx_serializer/u_stuffer/_11_ ),
    .A3(\u_tx_serializer/u_stuffer/_12_ ),
    .B1(\u_tx_serializer/stuff_bit_stb ),
    .B2(\u_tx_serializer/u_stuffer/_13_ ),
    .Y(\u_tx_serializer/u_stuffer/_01_ ));
 sky130_fd_sc_hd__o211ai_1 \u_tx_serializer/u_stuffer/_32_  (.A1(\u_tx_serializer/u_stuffer/_13_ ),
    .A2(\u_tx_serializer/u_stuffer/_06_ ),
    .B1(\u_tx_serializer/stuff_bit_in ),
    .C1(\u_tx_serializer/u_stuffer/_08_ ),
    .Y(\u_tx_serializer/u_stuffer/_14_ ));
 sky130_fd_sc_hd__a31oi_1 \u_tx_serializer/u_stuffer/_33_  (.A1(\u_tx_serializer/u_stuffer/run [1]),
    .A2(\u_tx_serializer/u_stuffer/run [0]),
    .A3(\u_tx_serializer/stuff_bit_stb ),
    .B1(\u_tx_serializer/u_stuffer/run [2]),
    .Y(\u_tx_serializer/u_stuffer/_15_ ));
 sky130_fd_sc_hd__a21oi_1 \u_tx_serializer/u_stuffer/_34_  (.A1(\u_tx_serializer/stuff_bit_stb ),
    .A2(\u_tx_serializer/u_stuffer/_14_ ),
    .B1(\u_tx_serializer/u_stuffer/_15_ ),
    .Y(\u_tx_serializer/u_stuffer/_02_ ));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_stuffer/_35_  (.CLK(clknet_leaf_19_clk_144),
    .D(\u_tx_serializer/u_stuffer/_00_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_stuffer/run [0]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_stuffer/_36_  (.CLK(clknet_leaf_20_clk_144),
    .D(\u_tx_serializer/u_stuffer/_01_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_stuffer/run [1]));
 sky130_fd_sc_hd__dfrtp_1 \u_tx_serializer/u_stuffer/_37_  (.CLK(clknet_leaf_20_clk_144),
    .D(\u_tx_serializer/u_stuffer/_02_ ),
    .RESET_B(rst_144_n),
    .Q(\u_tx_serializer/u_stuffer/run [2]));
 assign Clock = clk_utmi;
 assign tx_dn = ser_tx_dn;
 assign tx_dp = ser_tx_dp;
 assign pullup_en = termsel_s2;
endmodule
