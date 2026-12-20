      * machine backend: INITIALIZE -- numeric (DISPLAY, COMP-3, BINARY)
      * and numeric-edited items to zero, the rest to spaces, in every
      * occurrence of nested OCCURS; FILLER only WITH FILLER; items under
      * a REDEFINES left alone; a subscripted target; REPLACING.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MINIT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 REC.
          05 R-NAME             PIC X(4).
          05 R-QTY              PIC S9(3)V9.
          05 R-PACKED           PIC 9(3) COMP-3.
          05 R-BIN              PIC S9(4) BINARY.
          05 R-EDIT             PIC ZZ9.99.
          05 FILLER             PIC X(2).
          05 R-ROW OCCURS 2.
             10 R-CODE          PIC X.
             10 R-CELL          PIC 9 OCCURS 3.
          05 R-ALT              PIC X(3).
          05 R-ALT-N REDEFINES R-ALT PIC 9(3).
       01 CLIENTS.
          05 CLIENT OCCURS 3.
             10 C-ID            PIC 9(2).
             10 C-NAME          PIC X(3).
       01 LONE                  PIC X(5).
       01 I                     PIC 9.
       PROCEDURE DIVISION.
           MOVE ALL "*" TO REC
           INITIALIZE REC
           DISPLAY "[" REC "]"
           DISPLAY R-QTY " " R-EDIT
           MOVE ALL "*" TO REC
           INITIALIZE REC WITH FILLER
           DISPLAY "[" REC "]"
           MOVE ALL "*" TO REC
           INITIALIZE REC REPLACING NUMERIC BY 7
                                    ALPHANUMERIC BY "ab"
           DISPLAY "[" REC "]"
           DISPLAY R-QTY " " R-NAME " " R-CELL(2, 3)
           MOVE ALL "#" TO CLIENTS
           INITIALIZE CLIENT(2)
           DISPLAY "[" CLIENTS "]"
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 3
               INITIALIZE C-NAME(I) REPLACING ALPHANUMERIC BY "z"
           END-PERFORM
           DISPLAY "[" CLIENTS "]"
           MOVE "hello" TO LONE
           INITIALIZE LONE
           DISPLAY "[" LONE "]"
           STOP RUN.
