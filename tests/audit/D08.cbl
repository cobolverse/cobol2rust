       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 D.
          05 D8 PIC 9(8) VALUE 20261213.
          05 DP REDEFINES D8.
             10 YY PIC 9(4).
             10 MM PIC 99.
             10 DD PIC 99.
       01 T.
          05 TX PIC X(6) VALUE "AABBCC".
          05 TE REDEFINES TX PIC XX OCCURS 3.
       01 P.
          05 PX PIC X(3) VALUE SPACES.
          05 PP REDEFINES PX PIC S9(5) COMP-3.
       PROCEDURE DIVISION.
           DISPLAY YY "-" MM "-" DD " " TE(2).
           MOVE 99 TO DD.
           MOVE "ZZ" TO TE(3).
           MOVE -321 TO PP.
           DISPLAY D8 " " TX " " PP.
           STOP RUN.
