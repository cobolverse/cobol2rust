      * REDEFINES: elementary, group and 01-level overlays share bytes
      * (audit D07, D08). Zoned signs and COMP-3 follow GnuCOBOL's
      * layout. Expected output verified against GnuCOBOL 3.1.2.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. REDEFINESTEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-DATE.
          05 WS-DATE-N    PIC 9(8) VALUE 20261213.
          05 WS-DATE-X REDEFINES WS-DATE-N.
             10 WS-YYYY   PIC 9(4).
             10 WS-MM     PIC 99.
             10 WS-DD     PIC 99.
          05 WS-AFTER     PIC X(3) VALUE "END".
       01 WS-AMOUNT       PIC S9(5)V99 VALUE -123.45.
       01 WS-AMOUNT-X REDEFINES WS-AMOUNT PIC X(7).
       01 WS-REC.
          05 WS-KIND      PIC X VALUE "A".
          05 WS-BODY      PIC X(6) VALUE "ABC123".
          05 WS-BODY-A REDEFINES WS-BODY.
             10 WS-NAME   PIC X(3).
             10 WS-NUM    PIC 9(3).
          05 WS-BODY-B REDEFINES WS-BODY.
             10 WS-PACK   PIC S9(5) COMP-3.
             10 FILLER    PIC X(3).
       01 WS-TABLE-AREA.
          05 WS-CODES     PIC X(6) VALUE "AABBCC".
          05 WS-CODE REDEFINES WS-CODES PIC XX OCCURS 3.
       01 WS-ALT REDEFINES WS-TABLE-AREA.
          05 WS-ALT-FIRST PIC X(2).
          05 WS-ALT-REST  PIC X(4).
       01 WS-I            PIC 9.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "date " WS-YYYY "/" WS-MM "/" WS-DD.
           MOVE 07 TO WS-MM.
           DISPLAY "after month move " WS-DATE-N " " WS-AFTER.
           ADD 1 TO WS-DATE-N.
           DISPLAY "day " WS-DD.
           DISPLAY "group image [" WS-DATE "]".
           DISPLAY "amount bytes [" WS-AMOUNT-X "]".
           MOVE "0001000" TO WS-AMOUNT-X.
           DISPLAY "amount " WS-AMOUNT.
           MOVE "0004567" TO WS-AMOUNT-X.
           DISPLAY "amount " WS-AMOUNT.
           DISPLAY "name " WS-NAME " num " WS-NUM.
           ADD 5 TO WS-NUM.
           DISPLAY "body " WS-BODY.
           MOVE -1234 TO WS-PACK.
           DISPLAY "pack " WS-PACK.
           MOVE 42 TO WS-PACK.
           DISPLAY "pack " WS-PACK.
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 3
               DISPLAY "code " WS-I " " WS-CODE(WS-I)
           END-PERFORM.
           MOVE "ZZ" TO WS-CODE(2).
           DISPLAY "codes " WS-CODES " first " WS-ALT-FIRST
               " rest " WS-ALT-REST.
           MOVE "QQQQ" TO WS-ALT-REST.
           DISPLAY "codes " WS-CODES.
           MOVE "12345678" TO WS-DATE-X.
           DISPLAY "date-x move " WS-DATE-N " " WS-YYYY.
           MOVE SPACES TO WS-REC.
           MOVE "N" TO WS-KIND.
           DISPLAY "rec [" WS-REC "]".
           INITIALIZE WS-REC.
           DISPLAY "init [" WS-REC "]".
           IF WS-BODY-A = SPACES DISPLAY "body-a blank".
           STOP RUN.
