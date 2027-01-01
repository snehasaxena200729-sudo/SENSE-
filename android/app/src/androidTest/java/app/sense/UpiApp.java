package app.sense;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/** Stands for a payment app in the tests: shows what it was asked to pay. In Java, because it runs without the app's Kotlin. */
public class UpiApp extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        TextView text = new TextView(this);
        text.setText("PAY " + getIntent().getDataString());
        setContentView(text);
    }
}
