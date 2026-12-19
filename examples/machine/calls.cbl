      * machine backend: several programs in one source, linked into one
      * Rust program. CALL by literal name, BY REFERENCE / CONTENT /
      * VALUE, RETURNING, a RECURSIVE program with LOCAL-STORAGE, an
      * EXTERNAL record both programs share, and EXIT PROGRAM (a no-op
      * in the program the run starts with).
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MCALLS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 SHARED EXTERNAL.
          05 CALLS-MADE     PIC 9(4).
       01 N                 PIC 9(2).
       01 RESULT            PIC 9(18).
       01 GREETING          PIC X(12) VALUE "hello".
       01 RC                PIC S9(9) COMP-5.
       PROCEDURE DIVISION.
           MOVE 0 TO CALLS-MADE
           PERFORM VARYING N FROM 1 BY 4 UNTIL N > 20
               CALL "FACT" USING BY CONTENT N BY REFERENCE RESULT
               DISPLAY N "! = " RESULT
           END-PERFORM
           CALL "SHOUT" USING BY REFERENCE GREETING
           DISPLAY "after SHOUT: " GREETING
           CALL "SHOUT" USING BY CONTENT GREETING
           DISPLAY "after BY CONTENT: " GREETING
           MOVE 7 TO RC
           CALL "TWICE" USING BY VALUE RC RETURNING RC
           DISPLAY "TWICE returned " RC
           DISPLAY "calls made: " CALLS-MADE
           EXIT PROGRAM.
           DISPLAY "still here after EXIT PROGRAM"
           CALL "NOSUCH" ON EXCEPTION DISPLAY "no NOSUCH program"
           END-CALL
           STOP RUN.
       END PROGRAM MCALLS.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. FACT RECURSIVE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 SHARED EXTERNAL.
          05 CALLS-MADE     PIC 9(4).
       LOCAL-STORAGE SECTION.
       01 K                 PIC 9(2).
       01 SUB               PIC 9(18).
       LINKAGE SECTION.
       01 L-N               PIC 9(2).
       01 L-R               PIC 9(18).
       PROCEDURE DIVISION USING L-N L-R.
           ADD 1 TO CALLS-MADE
           IF L-N < 2
               MOVE 1 TO L-R
               GOBACK
           END-IF
           COMPUTE K = L-N - 1
           CALL "FACT" USING K SUB
           COMPUTE L-R = L-N * SUB
           GOBACK.
       END PROGRAM FACT.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHOUT.
       DATA DIVISION.
       LINKAGE SECTION.
       01 L-TEXT            PIC X(12).
       PROCEDURE DIVISION USING L-TEXT.
           INSPECT L-TEXT CONVERTING "abcdefghijklmnopqrstuvwxyz"
                                  TO "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
           STRING L-TEXT DELIMITED BY SPACE "!" DELIMITED BY SIZE
               INTO L-TEXT
           EXIT PROGRAM.
       END PROGRAM SHOUT.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. TWICE.
       DATA DIVISION.
       LINKAGE SECTION.
       01 L-V               PIC S9(9) COMP-5.
       PROCEDURE DIVISION USING BY VALUE L-V.
           COMPUTE RETURN-CODE = L-V * 2
           GOBACK.
       END PROGRAM TWICE.
