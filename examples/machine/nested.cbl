      * backend: auto -- run_tests.py compiles this one without
      * --backend machine: nested programs and a LINKAGE SECTION must
      * make cobol2rust pick the machine backend by itself.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. NESTMAIN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-REC.
          05 WS-COUNT       PIC 9(4) VALUE 12.
          05 WS-WORD        PIC X(5) VALUE "HELLO".
       01 WS-TOTAL          PIC S9(6) COMP-5 VALUE 0.
       PROCEDURE DIVISION.
           CALL "DOUBLER" USING WS-REC
           DISPLAY WS-COUNT " " WS-WORD
           CALL "DOUBLER" USING WS-REC
           DISPLAY WS-COUNT " " WS-WORD
           CALL "ADDER" USING BY CONTENT WS-COUNT
                              BY REFERENCE WS-TOTAL
           MOVE 7 TO WS-COUNT
           CALL "ADDER" USING BY CONTENT WS-COUNT
                              BY REFERENCE WS-TOTAL
           DISPLAY "total " WS-TOTAL
           STOP RUN.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. DOUBLER.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-REC.
          05 LK-COUNT       PIC 9(4).
          05 LK-WORD        PIC X(5).
       PROCEDURE DIVISION USING LK-REC.
           COMPUTE LK-COUNT = LK-COUNT * 2
           IF LK-WORD = "HELLO"
               MOVE "BYE" TO LK-WORD
           ELSE
               MOVE "AGAIN" TO LK-WORD
           END-IF
           GOBACK.
       END PROGRAM DOUBLER.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. ADDER.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-N              PIC 9(4).
       01 LK-SUM            PIC S9(6) COMP-5.
       PROCEDURE DIVISION USING LK-N LK-SUM.
           ADD LK-N TO LK-SUM
           GOBACK.
       END PROGRAM ADDER.

       END PROGRAM NESTMAIN.
