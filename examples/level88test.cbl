      * Level-88 condition names (audit D03, D04, D05, K04, M14) and
      * SET UP BY / DOWN BY (M15). Expected output verified against
      * GnuCOBOL 3.1.2.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. LEVEL88TEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-STATUS       PIC X VALUE "A".
          88 ST-ACTIVE    VALUE "A".
          88 ST-CLOSED    VALUE "C" "X".
          88 ST-KNOWN     VALUES ARE "A", "C", "X".
       01 WS-REC.
          05 WS-CODE      PIC 99 VALUE 0.
             88 CODE-LOW  VALUE 1 THRU 9.
             88 CODE-HIGH VALUE 50 THROUGH 99.
             88 CODE-ODD  VALUE 11, 13, 15 THRU 17.
          05 WS-AMT       PIC S9(3)V99 VALUE -1.50.
             88 AMT-NEG   VALUE -999.99 THRU -0.01.
             88 AMT-ZERO  VALUE ZERO.
       01 WS-EOF          PIC X VALUE "N".
          88 END-OF-FILE  VALUE "Y" WHEN SET TO FALSE IS "N".
       01 WS-NAME         PIC X(5) VALUE SPACES.
          88 NAME-BLANK   VALUE SPACES.
       01 WS-TBL.
          05 WS-FLAG      PIC 9 OCCURS 3.
             88 FLAG-ON   VALUE 1.
       01 WS-I            PIC 9 VALUE 0.
       01 WS-K            PIC 99 VALUE 10.
       PROCEDURE DIVISION.
       MAIN-PARA.
           IF ST-ACTIVE DISPLAY "active" END-IF.
           IF NOT ST-CLOSED DISPLAY "not closed" END-IF.
           SET ST-CLOSED TO TRUE.
           DISPLAY "status after SET TRUE: " WS-STATUS.
           IF ST-CLOSED AND ST-KNOWN DISPLAY "closed and known" END-IF.
           MOVE "X" TO WS-STATUS.
           IF ST-CLOSED DISPLAY "X is closed too" END-IF.
           MOVE "Q" TO WS-STATUS.
           IF NOT ST-KNOWN DISPLAY "Q is unknown" END-IF.
           PERFORM VARYING WS-CODE FROM 0 BY 4 UNTIL WS-CODE > 60
               EVALUATE TRUE
                   WHEN CODE-LOW  DISPLAY WS-CODE " low"
                   WHEN CODE-HIGH DISPLAY WS-CODE " high"
                   WHEN CODE-ODD  DISPLAY WS-CODE " odd"
                   WHEN OTHER     DISPLAY WS-CODE " other"
               END-EVALUATE
           END-PERFORM.
           IF AMT-NEG DISPLAY "amount negative" END-IF.
           MOVE 0 TO WS-AMT.
           IF AMT-ZERO AND NOT AMT-NEG DISPLAY "amount zero" END-IF.
           SET END-OF-FILE TO TRUE.
           IF END-OF-FILE DISPLAY "eof " WS-EOF END-IF.
           SET END-OF-FILE TO FALSE.
           IF NOT END-OF-FILE DISPLAY "not eof " WS-EOF END-IF.
           IF NAME-BLANK DISPLAY "name blank" END-IF.
           MOVE 0 TO WS-EOF.
           PERFORM COUNT-UP UNTIL END-OF-FILE.
           SET FLAG-ON(2) TO TRUE.
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 3
               IF FLAG-ON(WS-I)
                   DISPLAY "flag " WS-I " on"
               ELSE
                   DISPLAY "flag " WS-I " off"
               END-IF
           END-PERFORM.
           SET WS-K UP BY 5.
           DISPLAY "up by 5: " WS-K.
           SET WS-K DOWN BY 12.
           DISPLAY "down by 12: " WS-K.
           STOP RUN.
       COUNT-UP.
           ADD 1 TO WS-I.
           DISPLAY "count " WS-I.
           IF WS-I > 2
               SET END-OF-FILE TO TRUE
           END-IF.
